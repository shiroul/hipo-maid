import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.discord_fetch import _messages_url

def test_messages_url():
    assert (_messages_url(1580663129128435733) ==
            "https://discord.com/api/v10/channels/1580663129128435733/messages")
