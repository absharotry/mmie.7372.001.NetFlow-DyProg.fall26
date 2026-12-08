# Dataset sources

The six DIMACS minimum-cost-flow files in this folder are not committed (see `../.gitignore`).
`vision.txt` alone is 286 MB. **Still to record:** how they reached the author (Canvas page or URL).

The notebook cites them as standard minimum-cost-flow benchmark families (Kovács, 2015). The file
headers below say how each one was made.

| File | Nodes | Arcs | Bytes | Header |
|---|---|---|---|---|
| grid5.txt | 2,027 | 4,050 | 88,203 | max-flow min-cost on a 45 by 45 grid; cap [0, 1000], cost [0, 10000] |
| griden.txt | 1,025 | 8,200 | 170,290 | GRIDGEN, 32 x 32 grid, 32 sources, 32 sinks |
| netgen3.txt | 2,048 | 16,384 | 356,713 | NETGEN (C version), problem 11 |
| road.txt | 519,157 | 1,266,876 | 30,012,376 | from a road network; costs are travel times, capacities 1 |
| goto.txt | 32,768 | 262,144 | 6,255,141 | GOTO grid example, MAXCAP 10000, MAXCOST 1000 |
| vision.txt | 1,949,698 | 11,520,153 | 299,472,115 | from a max-flow problem; supply = max flow value, cost = r x capacity with r in 0.9..1.1 |

## SHA-256 checksums

Computed on 2026-12-08 from the files used for both result sets (`full_run_results/`, `mac_run_results/`).

```
6bd4518f611d6347fe11d97718a7097b8db6606448a913c99614806708df7330  grid5.txt
d48ccbdf7e13f648bb1f6da08cbdd47e0748922480744235c2afef1e160e7093  griden.txt
679849326b6ca20626a5cf2add95a52fd66df4bd69a48b811e7697f4933a3048  netgen3.txt
9ff8d3fbbfc0c735d7cd1186aca999d1c4c2d4242312dff4bad0a2ed4ee868df  road.txt
cd32251a9203ee6ffe884921a0efc85045322b105da79d678dd4bb7bafce76a7  goto.txt
a9e49b72fb1791168ff78906140a22e6923623ec4ee2978a40f8268d77dfb708  vision.txt
```

Check them with `shasum -a 256 -c` after saving the block above to a file in this folder.
