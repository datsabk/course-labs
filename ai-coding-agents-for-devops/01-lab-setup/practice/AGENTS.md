# Rules for this folder

- `deployment.yaml` is a Kubernetes Deployment for the app `hello`. Keep its name, labels and image.
- Indent YAML with two spaces. Add no comments and no new fields unless the task asks for them.
- Change only the lines the task needs.
- After every change, run the check: the action `run_check` with the target `check`. Finish only when it prints PASS.
- Never edit `Makefile` or this file.
