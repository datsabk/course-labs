# The checks of the CI lab, as you run them on your laptop. Run them in this folder: make test
# The workflow's test job runs the same command. .PHONY makes make run the recipe every time.
.PHONY: test

# test: the six unit tests of app/budget.py, one line per test (Python standard library only, no install).
# -s tests is where the tests are; -t . makes this folder the top, so the tests can import app.budget.
test:
	python3 -m unittest discover -s tests -t . -v
