# Lab shell for lesson 16 of Computers & Linux Fundamentals: your first Bash script.
# Debian 13 (trixie), point release 13.8, slim variant. Its bash is version 5.2.37.
# Debian stable only receives security and bug fixes, so the tools behave the same on every rebuild.
FROM debian:13.8-slim

# nano is a small text editor, so you can write hello.sh inside the lab shell.
# Everything else the lesson uses (bash, env, chmod, cat, whoami, printf) is already in the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nano \
    && rm -rf /var/lib/apt/lists/*

# compose.yaml shares this lab folder with the container at /lab.
WORKDIR /lab
CMD ["bash"]
