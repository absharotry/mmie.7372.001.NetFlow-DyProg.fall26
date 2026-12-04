# Final project: quoting HMLV jobs under rework, scrap and due dates

Course final project (MMIE 7372, Network Flows), built on the author's MSEC 7301 idea of an AI
quoting agent for high-mix, low-volume job shops. Decisions: `docs/decisions.md`.

## Working agreement (read this first)

- Work step by step; share the plan before execution; ask when making an assumption.
- Grassroots explanations, plain terms first. A realistic proof of concept beats a large unfinished scope.
- Keep code comments minimal and to the point.
- Never silently change a modeling decision. Ask.
- Paper target: IEEE conference format, under 5 pages. The draft and slides live outside this repo.

## Status (2026-11-27)

- [x] M0, M1, generalized-flow LP checks, simulator (tests pass)
- [x] M2 penalty and service versions, policy simulator (tests pass)
- [x] E2 in scenarios A, C, B; E3/E4 in A, C, B; Figs. 1-2
- [x] Colab notebook `hmlv_quoting.ipynb`
- [x] E5 many jobs sharing skilled hours (multicommodity flow, column generation), default shop (Dec 3)
- [x] E5 kept as a GitHub add-on, not in the final report (Dec 4)
- [x] Prop. 3 rate tested against finite differences (Dec 4)
- [ ] Final presentation (Dec 1, 2026); final report due date not yet known

Literature searches use only Web of Science and Google Scholar, run by the author.
