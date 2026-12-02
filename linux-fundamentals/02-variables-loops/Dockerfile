# Lab shell for lesson 17 of Computers & Linux Fundamentals: Bash variables, loops and conditions.
# Debian 13 (trixie), point release 13.8, slim variant (the same image as 01-first-script). Its bash is 5.2.37.
FROM debian:13.8-slim

# nano is a small text editor, so you can change LIMIT in check-sizes.sh inside the lab shell.
# Everything else the lesson uses (bash, stat, date, printf) is already in the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends nano \
    && rm -rf /var/lib/apt/lists/*

# Two practice files in /var/log, so that everyone sees one large file and one name with a space:
# app.log is 50000 lines of 29 bytes each ("INFO request served in 12 ms" plus a newline) = 1450000 bytes,
# over the script's 1 MB limit; "old app.log" is one line of 28 bytes.
RUN yes 'INFO request served in 12 ms' | head -n 50000 > /var/log/app.log \
    && echo 'INFO old log from last week' > '/var/log/old app.log'

# compose.yaml shares this lab folder with the container at /lab.
WORKDIR /lab
CMD ["bash"]
