// Keyboard + mouse movement for the office, and walk mode (you walk your own avatar up to a desk).
import * as THREE from 'three';

const typingInField = (e) => {
  const t = e.target;
  return t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
};
export const HOTKEYS = { 1: 'estimating', 2: 'bid_desk', 3: 'compliance', 4: 'procurement', 5: 'pm', 6: 'qa', 7: 'data_tracking', 8: 'improvement', 9: 'admin' };

/**
 * api: { cam, camera, dom, bounds:{minX,maxX,minZ,maxZ}, avatars, desks, setCam, focusAgent(id), openChat(id), openInspect(id),
 *        closePanels(), toast(msg), visitor(): {root, ch} | null, makeVisitor(): {root,ch}, solids: [[x0,z0,x1,z1]...], onWalkMode(on) }
 */
export function initControls(api) {
  const keys = new Set();
  let walk = null;          // {root, ch, heading}
  let follow = null;        // agent id the camera follows
  const nearDesk = { id: null };

  addEventListener('keydown', (e) => {
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (k === 'Escape') { api.closePanels(); follow = null; if (typingInField(e)) e.target.blur(); return; }   // Esc works from any field
    if (typingInField(e)) return;
    if (['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'w', 'a', 's', 'd', 'q', 'e', '+', '=', '-', '_'].includes(k)) {
      keys.add(k); api.cam.goal = null; if (!walk) follow = null; e.preventDefault(); return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (HOTKEYS[k]) { api.focusAgent(HOTKEYS[k]); follow = null; return; }
    if (k === 'g') { api.setCam('gm'); follow = null; return; }
    if (k === 'o') { api.setCam('overview'); follow = null; return; }
    if (k === 'l') { api.setCam('lounge'); follow = null; return; }
    if (k === 'f') { follow = api.selected?.() || 'gm'; api.toast(`Following ${api.avatars[follow]?.agent.name || follow} · press Esc to stop`); return; }
    if (k === 'm') { toggleWalk(); return; }
    if (k === 'h' || k === '?') { api.toggleHelp(); return; }
    if (k === 'Enter' && walk && nearDesk.id) { api.openChat(nearDesk.id); }
  });
  addEventListener('keyup', (e) => { keys.delete(e.key.length === 1 ? e.key.toLowerCase() : e.key); });
  addEventListener('blur', () => keys.clear());

  // double-click the floor: fly there
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2(), plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0), hit = new THREE.Vector3();
  api.dom.addEventListener('dblclick', (e) => {
    const r = api.dom.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, api.camera);
    if (ray.ray.intersectPlane(plane, hit)) {
      const t = clampTarget(hit.clone());
      if (walk) { walk.goal = [t.x, t.z]; return; }
      api.cam.goal = { target: t, r: Math.min(api.cam.r, 16), theta: api.cam.theta, phi: Math.min(api.cam.phi, 1.05) };
    }
  });

  function clampTarget(v) {
    const b = api.bounds;
    v.x = Math.min(b.maxX, Math.max(b.minX, v.x)); v.z = Math.min(b.maxZ, Math.max(b.minZ, v.z)); v.y = Math.max(0, Math.min(3, v.y));
    return v;
  }
  function blocked(x, z) {
    const b = api.bounds; if (x < b.minX + 0.6 || x > b.maxX - 0.6 || z < b.minZ + 0.6 || z > b.maxZ - 0.6) return true;
    for (const [x0, z0, x1, z1] of api.solids) if (x > x0 && x < x1 && z > z0 && z < z1) return true;
    return false;
  }
  function toggleWalk(on = !walk) {
    if (on && !walk) {
      walk = api.makeVisitor(); walk.heading = Math.PI; walk.goal = null;
      api.cam.goal = null; follow = null;
      api.toast('Walk mode: arrows or WASD to walk, Enter at a desk to talk, M to leave');
    } else if (!on && walk) { api.removeVisitor(); walk = null; api.setCam('overview'); }
    api.onWalkMode(!!walk);
  }

  const fwd = new THREE.Vector3(), right = new THREE.Vector3();
  function update(dt) {
    const c = api.cam;
    const ax = (keys.has('ArrowRight') || keys.has('d') ? 1 : 0) - (keys.has('ArrowLeft') || keys.has('a') ? 1 : 0);
    const az = (keys.has('ArrowUp') || keys.has('w') ? 1 : 0) - (keys.has('ArrowDown') || keys.has('s') ? 1 : 0);
    const rot = (keys.has('e') ? 1 : 0) - (keys.has('q') ? 1 : 0);
    const zoom = (keys.has('-') || keys.has('_') ? 1 : 0) - (keys.has('+') || keys.has('=') ? 1 : 0);
    if (walk) {
      const p = walk.root.position;
      let mx = 0, mz = 0;
      if (ax || az) {
        fwd.set(-Math.sin(c.theta), 0, -Math.cos(c.theta)); right.set(Math.cos(c.theta), 0, -Math.sin(c.theta));
        mx = fwd.x * az + right.x * ax; mz = fwd.z * az + right.z * ax; walk.goal = null;
      } else if (walk.goal) {
        const dx = walk.goal[0] - p.x, dz = walk.goal[1] - p.z, d = Math.hypot(dx, dz);
        if (d < 0.15) walk.goal = null; else { mx = dx / d; mz = dz / d; }
      }
      const len = Math.hypot(mx, mz), moving = len > 0.01;
      if (moving) {
        const sp = 3.2 * dt, nx = p.x + mx / len * sp, nz = p.z + mz / len * sp;
        if (!blocked(nx, p.z)) p.x = nx;
        if (!blocked(p.x, nz)) p.z = nz;
        const want = Math.atan2(mx, mz); let dh = want - walk.heading; dh = Math.atan2(Math.sin(dh), Math.cos(dh));
        walk.heading += dh * Math.min(1, dt * 10); walk.root.rotation.y = walk.heading;
      }
      api.animateVisitor(walk, moving, dt);
      c.theta += rot * dt * 1.6;
      c.r = Math.min(14, Math.max(4, c.r + zoom * dt * 8));
      c.phi += (1.05 - c.phi) * Math.min(1, dt * 3);
      c.target.lerp(new THREE.Vector3(p.x, 1.1, p.z), Math.min(1, dt * 6));
      // which desk am I at?
      let best = null, bd = 2.6;
      for (const [id, d] of Object.entries(api.desks)) { const g = d.group.position; const dd = Math.hypot(p.x - g.x, p.z - (g.z + 0.9)); if (dd < bd) { bd = dd; best = id; } }
      if (best !== nearDesk.id) { nearDesk.id = best; api.onNearDesk(best); }
      return;
    }
    if (ax || az || rot || zoom) {
      fwd.set(-Math.sin(c.theta), 0, -Math.cos(c.theta)); right.set(Math.cos(c.theta), 0, -Math.sin(c.theta));
      const sp = c.r * 0.9 * dt;
      c.target.addScaledVector(right, ax * sp).addScaledVector(fwd, az * sp);
      clampTarget(c.target);
      c.theta += rot * dt * 1.4;
      c.r = Math.min(70, Math.max(5, c.r * (1 + zoom * dt * 1.2)));
    }
    if (follow && api.avatars[follow]) {
      const p = api.avatars[follow].root.position;
      c.target.lerp(new THREE.Vector3(p.x, 1.2, p.z), Math.min(1, dt * 4));
    }
  }
  return { update, toggleWalk, isWalking: () => !!walk, setFollow: (id) => { follow = id; }, clampTarget, visitor: () => walk, nearDesk: () => nearDesk.id };
}
