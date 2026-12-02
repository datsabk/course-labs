# Lab shell for lesson 19 of Computers & Linux Fundamentals: a server health check in Bash.
# Debian 13 (trixie), point release 13.8, slim variant (the same image as the other labs).
FROM debian:13.8-slim

# procps adds free and uptime (and ps and pgrep). curl makes the web check's request, and
# ca-certificates lets it check https:// addresses too. cron is for scheduling the script,
# and nano is the editor you use to change a threshold. df, nproc, date, tee and awk are
# already in the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends procps curl ca-certificates cron nano \
    && rm -rf /var/lib/apt/lists/*

# Some Docker setups do not let a container set the login user ID, and if cron's PAM
# settings require pam_loginuid, cron then refuses to start jobs. Make that one step
# optional, as in 03-cron. If the line is not in /etc/pam.d/cron, sed changes nothing.
RUN if [ -f /etc/pam.d/cron ]; then \
      sed -i 's/^\(session[[:space:]]\+\)required\([[:space:]]\+pam_loginuid\.so\)/\1optional\2/' /etc/pam.d/cron; \
    fi

# compose.yaml shares this lab folder with the container at /lab.
# The container's time zone is UTC, so the times in the log are UTC.
WORKDIR /lab
CMD ["bash"]
