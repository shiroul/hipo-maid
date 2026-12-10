from rohan_bot import config

def test_paths():
    assert config.FRAMES_DIR.exists(), "recordings/frames should already exist"
    assert config.ANCHOR_DIR == config.ROOT / "assets" / "anchors"

def test_token_raises_without_env(monkeypatch):
    monkeypatch.delenv("DISCORD_TOKEN", raising=False)
    try:
        config.DISCORD_TOKEN()
        assert False, "should have raised"
    except RuntimeError:
        assert True
