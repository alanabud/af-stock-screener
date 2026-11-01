PY ?= python3
.PHONY: test lint fmt refresh screenshots
test:
	$(PY) -W ignore -m unittest discover -s tests -v
lint:
	ruff check .
fmt:
	ruff format .
refresh:
	$(PY) run.py refresh
screenshots:
	google-chrome --headless=new --no-sandbox --hide-scrollbars --window-size=1440,1000 --screenshot=out/dashboard-desktop.png file://$(CURDIR)/out/dashboard.html
	google-chrome --headless=new --no-sandbox --hide-scrollbars --window-size=390,1600 --screenshot=out/dashboard-mobile.png file://$(CURDIR)/out/dashboard.html
