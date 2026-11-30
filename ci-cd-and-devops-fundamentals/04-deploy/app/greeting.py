"""Read the sample app's greeting from message.txt next to this file.

The same code as in 02-docker-build. Print the greeting from the 04-deploy folder with:  python -m app.greeting
"""

from pathlib import Path

MESSAGE_FILE = Path(__file__).with_name("message.txt")


def greeting(message_file=MESSAGE_FILE):
    """Return the text of message_file, without spaces or newlines at either end."""
    text = Path(message_file).read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"{message_file} is empty")
    return text


if __name__ == "__main__":
    print(greeting())
