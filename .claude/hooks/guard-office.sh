#!/bin/sh
# Safety net for Claude sessions started by the office (office-ui/server.js sets EST_OFFICE_CHILD=1):
# no push to main/master, no force push, no push at all below the "push" level. Other sessions: no-op.
[ "$EST_OFFICE_CHILD" = "1" ] || exit 0
cmd=$(node -e 'let s="";process.stdin.on("data",c=>s+=c).on("end",()=>{try{process.stdout.write(String((JSON.parse(s).tool_input||{}).command||""))}catch{}})' 2>/dev/null)
case "$cmd" in
  *"git push"*)
    if [ "$EST_OFFICE_LEVEL" != "push" ]; then echo "Pushing is off at this permission level. Switch the chat to 'Can push'." >&2; exit 2; fi
    case "$cmd" in
      *" --force"*|*" -f "*|*" -f"|*"+"*) echo "Force push is never allowed from the office." >&2; exit 2 ;;
      *" main"*|*" master"*|*":main"*|*":master"*|*"HEAD:main"*) echo "Pushing to main is never allowed from the office. Use a claude/office-* branch and open a pull request." >&2; exit 2 ;;
    esac ;;
esac
exit 0
