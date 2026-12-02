# Lab shell for lesson 18 of Computers & Linux Fundamentals: cron jobs.
# Debian 13 (trixie), point release 13.8, slim variant (the same image as 01-first-script).
FROM debian:13.8-slim

# cron is the scheduler (the cron daemon and the crontab command).
# procps adds ps and pgrep, to check that cron is running.
# nano is the editor that crontab -e opens (compose.yaml sets EDITOR=nano).
RUN apt-get update \
    && apt-get install -y --no-install-recommends cron procps nano \
    && rm -rf /var/lib/apt/lists/*

# Some Docker setups do not let a container set the login user ID, and if cron's PAM
# settings require pam_loginuid, cron then refuses to start jobs. Make that one step
# optional. If the line is not in /etc/pam.d/cron, sed changes nothing.
RUN if [ -f /etc/pam.d/cron ]; then \
      sed -i 's/^\(session[[:space:]]\+\)required\([[:space:]]\+pam_loginuid\.so\)/\1optional\2/' /etc/pam.d/cron; \
    fi

# compose.yaml shares this lab folder with the container at /lab.
# The container's time zone is UTC, so cron's schedule and the times in the log are UTC.
WORKDIR /lab
CMD ["bash"]
