# HoopsDB: notes for agents

Read [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) before changing or testing the ratings model. It lists every idea tried, the results and the adoption rules. Add an entry for anything you test, including failures.

- [RATINGS.md](RATINGS.md): how the live model works and how it scores
- [ASSUMPTIONS.md](ASSUMPTIONS.md): where each constant came from and how much it matters
- [README.md](README.md): data, setup and the question app

Working rules:

- Never ship a model that beats Torvik this season but is worse overall.
- Betting lines, Torvik, KenPom and polls are benchmarks, never inputs.
- The live settings are `CURRENT` in `ratings.py`. Keep older versions reproducible.
- After changing the model or archive format, run `.venv/bin/python -m ratings ratings` and restart the server. A running server cannot read a new format.
- Tests: `.venv/bin/python -m unittest ratings.test_ratings ratings.test_hoops ratings.test_assumptions ratings.test_spreads ratings.test_style ratings.test_travel`
- `hoops-data/` is local and ignored by git. Logs of past runs are there.
