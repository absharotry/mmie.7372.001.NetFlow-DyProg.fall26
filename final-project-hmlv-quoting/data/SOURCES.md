# Dataset sources

The job structures come from FJSPLib, the flexible job-shop benchmarks collected by ScheduleOpt:
https://github.com/scheduleopt/benchmarks (folder `flexible-jobshop/instances/fjsp`), licensed
CC BY-SA 4.0. The study uses the 19 "core" instances: Brandimarte (1993) mk01-mk15 and Kacem,
Hammadi and Borne (2002) kacem1-kacem4, 344 jobs in all.

The files are not committed. `scripts/fetch_data.py` (or `hmlv.data.fetch()`) downloads them to
`data/raw/fjsp/` from commit `65cddc9ca61329b0fba5fa25bb13d919ceb15277` and checks every file
against the SHA-256 below. Set `HMLV_DATA` to use another folder.

| File | SHA-256 |
|---|---|
| Brandimarte1993/mk01.txt | d41e39a41d218ec19f5e9fb83a5a0bdc76dcfb93fa38a0d565318b3795c7d9fa |
| Brandimarte1993/mk02.txt | 44360812291e71cb7f891a21495eecfa281b3f196940cd13d5f6c2a528679ad2 |
| Brandimarte1993/mk03.txt | ede843eb1a261ebbeef09265d4de6adcf578b369d1af04cc779f91afbf73cd92 |
| Brandimarte1993/mk04.txt | b751cfef26d2b4a2af392107e69a9272eb3eebbd960592ed6557a1166a8670ee |
| Brandimarte1993/mk05.txt | 5b02c162a32a2089736310842d63ca84a14c6b2c471581d425e54f0edde0aa74 |
| Brandimarte1993/mk06.txt | a9978b79a4d3b22e7eb6721f64a9b08a3e9ee0f24a7dfbbf874fa021cf6049d1 |
| Brandimarte1993/mk07.txt | 77f883325b0cde6b1349a015c6dccdbb2d80c41d6452e56d1bc148587a3c7e7a |
| Brandimarte1993/mk08.txt | d06776e82c0fe7b00a705bda06759ad4668025fefd1125f6639fd62d9a8bbf18 |
| Brandimarte1993/mk09.txt | 93a7f6dc3ff60d87b88511f7f0a73ce7116f9e1399822176bb8bd0adf51b80eb |
| Brandimarte1993/mk10.txt | f926d3522a57571182799de36be8d883f2b9996740a7a05292687edcab6d6d06 |
| Brandimarte1993/mk11.txt | f1f02c236aa2db35fb9c4841f3367dc8b5c3be560f4abbcd50ac00c08e3aea89 |
| Brandimarte1993/mk12.txt | 4cd974c0d63caf0c07c55996ce6833e4c424a7eb5c52163d0497b497dbff43b2 |
| Brandimarte1993/mk13.txt | 43a9feab27578eae73846cd79682cc4960664b1fdd070f4275d538db5f153702 |
| Brandimarte1993/mk14.txt | 82117f847c16ca93edaad40075f0ebacbbad2d3daa8c8a084e6800dd4a8b0d9e |
| Brandimarte1993/mk15.txt | f0e124f5ffb8b702268e0010e596021a37d3d976f29bfde20271ed9acad83ded |
| KacemHammadiBorne2002/kacem1.txt | e7ac0416c62edda928ff61d7f116246de7f3048552489c20e2a5c63a3c27e27c |
| KacemHammadiBorne2002/kacem2.txt | a209a486173c3043420c9237dea6e1709d1987205269a0d23c617937742de3a8 |
| KacemHammadiBorne2002/kacem3.txt | bf695b7be877b42948a1036b895779c4eeabee34508b5f716328b5708ae83013 |
| KacemHammadiBorne2002/kacem4.txt | 1882d27c3e61e2b714faaf80434ddeb31aa56073d47095d5f3c40a8f43fdc447 |

## File format

First line: number of jobs, number of machines, average machines per operation. Then one line per
job: the number of operations, and for each operation the number of eligible machines followed by
(machine, processing time) pairs. Times are unitless; the generator rescales each instance so its
median option time is 2 hours.

## What the generator adds

Everything else (machine rates and tiers, operator levels, success rates, rework share, CAM,
missing tools, material, due dates) is generated with a seed per instance from `src/hmlv/registry.py`.
These values are labeled assumptions, not shop data.
