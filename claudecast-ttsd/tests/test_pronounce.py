from ttsd.pronounce import Pronouncer


def test_words_versions_and_codes():
    say = Pronouncer({"mise": "meez"})
    assert say("Copy .env after the rollback in Lokalise.") == "Copy dot E N V after the roll back in Localize."
    assert say("Released v2.1.3 today.") == "Released version 2 point 1 point 3 today."
    assert say("It returned error 404.") == "It returned error four oh four."
    assert say("Run mise install, not promise.") == "Run meez install, not promise."


def test_slash_commands_but_not_paths():
    say = Pronouncer({})
    assert say("Run /reload-plugins now.") == "Run slash reload plug-ins now."
    assert say("See /Users/me/x and a/b.") == "See /Users/me/x and a/b."
