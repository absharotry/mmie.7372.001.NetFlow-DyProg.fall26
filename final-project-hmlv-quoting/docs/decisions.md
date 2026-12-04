# Modeling decisions

Each entry: what was decided, and why. Dates are when the author approved it.

## Problem and objective

- One job at a time; the quote is a route (machine and operator level per step). Objective: the
  expected cost of one good part. With a due date, add $50 per late hour (penalty version) or require
  90% on time (service version). (Nov 16)
- An attempt passes with probability r; a failure is reworked with probability rho = 0.7 (same option,
  run only, no new setup) or scraps the part, which restarts the job at step 1 with new material. (Nov 16)
- Expected cost of a route = A / P + CAM (Proposition 1). CAM programs are paid once per step. (Nov 27)

## Parameters (calibration C, scenarios A and B for sensitivity)

- Machine tiers: each instance's machines are ranked by median relative processing time and split
  into thirds: premium CNC ($90-130/h, 1.5 h setup), standard CNC ($45-70/h, 1.0 h) and manual
  ($25-40/h, 0.5 h). The operator attends 30% of a CNC run and all of a manual run; only CNC options
  need CAM. 164 machines are in use (4-15 per instance); counts per instance are in the README.
- Operators are skill levels, not a headcount: each job is quoted alone, so an operator of the chosen
  level is assumed available after a random wait, and the shadow price on skilled hours stands in for
  competition from other jobs. A fixed crew needs many jobs at once (multicommodity flow), left for
  later. (recorded Nov 28)

- Operator levels novice / experienced / expert: first-pass success 0.88 / 0.94 / 0.98, speed
  1.2 / 1.0 / 0.8, run-time CV 0.3 / 0.2 / 0.1, mean wait 0 / 1 / 4 h, shadow price on skilled hours
  0 / 20 / 60 $/h. Novices do not run premium machines. (Nov 27)
- Scenario A (lower quality): success 0.85 / 0.92 / 0.97, rho = 0.6. Scenario B (higher quality):
  0.90 / 0.95 / 0.98, rho = 0.8. (Nov 27)
- Missing tools (20% per step and machine) are ordered at release and arrive 24-72 h later; a step on
  that machine cannot start before then. (Nov 27; replaced "wait at first use", which made restarts
  depend on history)
- Due dates at 1.1, 1.3 and 1.5 x the expected time of the fastest route. (Nov 16)

## Methods

- M0: shortest path on averages. M1: Dinkelbach sweeps for min A / P, then exact label-setting for
  A / P + CAM. Cross-checked against brute force and the generalized-flow LP (HiGHS).
- M2: backward DP over 0.25 h time buckets; exact because every attempt advances time. Past the due
  date and the last tool arrival the value is linear in time and comes from a time-free DP. The service
  version uses Lagrangian bisection on a price per late job.
- One approximation in M2: a restart may move an already reached step to another machine without
  paying CAM again. The simulator charges it; the effect is at most 1.6% (mean 0.08%).
- Results are means over jobs with bootstrap 95% intervals; due-date results come from 4,000 simulated
  runs per policy and job.

## Many jobs at once (E5, multicommodity flow): add-on, not used in the final report

- Each instance is one week of quote requests. Its jobs share the week's experienced and expert hours;
  novice hours are not limited. Capacity is on expected operator hours per good part (setup and attended
  run, rework and restarts included), not a schedule. (Dec 3)
- Base costs drop the assumed $20/$60 charge on skilled hours; the price on those hours comes from the
  batch LP. With a price y on hours, a route's cost is its zero-charge cost plus y times its hours, exactly,
  so each job's pricing problem is M1 with the charge set to y. (Dec 3)
- Capacity sweeps (approved Dec 3): A caps both levels at 100/75/50% of the hours the standalone quotes
  ($20/$60) use; B caps expert hours only at 100/75/50/25/10% of what the jobs use when skilled hours are
  free. With free hours no job uses experienced operators, so B leaves experienced hours uncapped. The 10%
  point was added after 25% still gave expert prices well below $60.
- Method: column generation. The master LP picks a mix of routes per job within the hours; Dinkelbach on
  the repriced job proposes routes, and exact M1 confirms convergence and gives a Lagrangian lower bound.
  An integer program over the routes found gives one route per job; its gap to the LP bound is reported.
  Hours beyond capacity cost $10,000/h, which only flags caps that the routes found cannot meet.
- At very tight caps (a fifth of normal use) the best one-route-per-job answer can use routes that are not
  optimal at any prices, so the integer step may miss it or need overtime; the tests check this ordering.
  A price is undefined when its cap is zero (sweep A on the Kacem instances, whose quotes use no experts).

## Reproducibility note

The committed result files were produced before the simulation seed was fixed (they used Python's
per-session string hash of the job name). Closed-form costs (Table I) are exact; simulated values
will differ from a rerun only by simulation noise. Reruns now use `zlib.crc32(job name)` and repeat
exactly.
