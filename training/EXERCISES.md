# Exercises (do them in Claude Code; check against ANSWER-KEY.md)

1. Run the training job. What are the direct cost and the price?
2. Why does `--client` refuse the training job? How many rates block it?
3. Change L-101 pipe from 1,200 LF to 1,500 LF (copy the job folder first). New direct cost and price?
4. Set `bond_required: true` on the original job. What is the bond and the new price?
5. How many field butt welds does the engine assume on L-101 pipe, and from which rule?
6. List the 5 RFIs. Which ones could change the price most?
7. Write a calibration file with ONE company rate (any key, made-up TEST source) and run `--calibration`.
   What changes on the Justification?
8. Break a gate on purpose: give an MTO row a negative quantity. What happens?
9. Ask Gaizka: "Add a new assembly: hot taps, priced per NPS." It should add the rate key, a test and a log row.
10. Roofing: run `cd engine && OMP_THREAD_LIMIT=1 python3 new_job.py projects/TEST-SYNTH/plans/R-101-synthetic-roof-plan.pdf --name "Drill"`
    and open the Bid Package PDF. Which gates ran?
