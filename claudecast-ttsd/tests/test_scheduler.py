from ttsd.scheduler import Line, Scheduler


def take(s: Scheduler):
    u = s.next(timeout=0)
    s.done(u)
    return u


def test_current_tab_is_spoken_in_full_without_label():
    s = Scheduler(background_max_sentences=1)
    s.focus("a")
    s.add(Line("a", "admin-web", "One. Two. Three."))
    u = take(s)
    assert u.text == "One. Two. Three."


def test_background_tab_is_short_with_label_and_merges_its_lines():
    s = Scheduler(background_max_sentences=2)
    s.focus("a")
    s.add(Line("b", "db", "Refactor done."))
    s.add(Line("b", "db", "Tests pass. PR is open."))
    u = take(s)
    assert u.text == "Your session in db is ready for you. Refactor done. Tests pass."
    assert s.next(timeout=0) is None


def test_label_only_when_session_changes():
    s = Scheduler()
    s.focus("b")
    s.add(Line("b", "db", "First."))
    take(s)
    s.focus("a")
    s.add(Line("b", "db", "Second."))
    assert take(s).text == "Second."
    s.add(Line("c", "web", "Third."))
    u = take(s)
    assert u.text == "Your session in web is ready for you. Third." and u.new_session


def test_urgent_jumps_the_queue_and_interrupts():
    s = Scheduler()
    s.add(Line("b", "db", "Normal."))
    playing = s.next(timeout=0)
    s.add(Line("c", "web", "Later."))
    assert s.add(Line("d", "api", "SQL injection.", "urgent", "urgent"))
    s.done(playing)
    assert take(s).text == "Your session in api needs you now. SQL injection."


def test_low_lines_from_several_tabs_merge():
    s = Scheduler(background_max_sentences=1)
    s.add(Line("b", "db", "Finished. Extra detail.", priority="low"))
    s.add(Line("c", "web", "Finished too.", priority="low"))
    u = take(s)
    assert u.text == "Two updates. db: Finished. web: Finished too."


def test_focus_swaps_own_background_lines_for_the_full_message():
    s = Scheduler()
    s.add(Line("b", "db", "Waiting for you."))
    s.focus("b")
    assert take(s).text == "Waiting for you."
    assert s.next(timeout=0) is None


def test_away_holds_lines_and_recaps_on_return():
    s = Scheduler()
    s.set_away(True)
    s.add(Line("b", "db", "Done. More."))
    s.add(Line("c", "web", "Needs a font."))
    assert s.next(timeout=0) is None
    s.set_away(False)
    assert take(s).text == "While you were away. db: Done. web: Needs a font."


def test_away_still_speaks_urgent():
    s = Scheduler()
    s.set_away(True)
    s.add(Line("b", "db", "Deploy failed.", "urgent", "urgent"))
    assert take(s).text == "Your session in db needs you now. Deploy failed."


def test_mute_drops_but_replay_works():
    s = Scheduler()
    s.set_muted(True)
    s.add(Line("b", "db", "One."))
    s.add(Line("b", "db", "Two."))
    s.set_muted(False)
    assert s.next(timeout=0) is None
    assert s.replay("b")
    assert take(s).text == "db: One. Two."


def test_stop_drops_tab_and_reports_playing():
    s = Scheduler()
    s.add(Line("b", "db", "Playing."))
    s.next(timeout=0)
    s.add(Line("b", "db", "Pending."))
    assert s.stop("b")
    assert not s.pending


def test_current_tab_uses_foreground_voice():
    s = Scheduler()
    s.focus("a")
    s.add(Line("a", "web", "Mine."))
    assert not take(s).background
    s.add(Line("b", "db", "Theirs."))
    assert take(s).background


def test_background_frame_names_topic_and_question():
    s = Scheduler(background_max_sentences=1)
    s.add(Line("b", "office dashboard", "Which chart do you want?", topic="the revenue chart"))
    assert take(s).text == "Your session about the revenue chart in office dashboard has a question. Which chart do you want?"


def test_background_cap_holds_across_streamed_sentences():
    s = Scheduler(background_max_sentences=1)
    s.add(Line("b", "my hacks", "Ten seconds went by."))
    take(s)
    s.add(Line("b", "my hacks", "Hello again!"))
    assert s.next(timeout=0) is None
    s.add(Line("b", "my hacks", "Deploy failed.", "urgent", "urgent"))
    assert take(s).text == "Deploy failed."
    s.add(Line("b", "my hacks", "Also, run the tests.", essential=True))
    assert s.next(timeout=0) is None


def test_focus_reads_unheard_message_in_full_once():
    s = Scheduler(background_max_sentences=1)
    s.focus("a")
    s.add(Line("b", "db", "Done. Tests pass."))
    s.add(Line("b", "db", "Also, push the branch.", essential=True))
    take(s)
    assert s.next(timeout=0) is None
    s.focus("b")
    u = take(s)
    assert u.text == "Tests pass. Also, push the branch." and not u.background
    s.focus("a")
    s.focus("b")
    assert s.next(timeout=0) is None


def test_focus_does_not_repeat_a_message_heard_in_front():
    s = Scheduler()
    s.focus("b")
    s.add(Line("b", "db", "Done. Tests pass."))
    take(s)
    s.focus("a")
    s.focus("b")
    assert s.next(timeout=0) is None


def test_background_skips_a_long_opening_and_focus_plays_it():
    s = Scheduler(background_max_sentences=1, background_max_words=5)
    s.focus("a")
    s.add(Line("b", "db", "The migration finished and every table now has its new index. Merge it?"))
    assert take(s).text == "Your session in db has a question."
    s.focus("b")
    assert take(s).text == "The migration finished and every table now has its new index. Merge it?"


def test_focus_on_a_stale_message_plays_nothing_but_replay_works():
    s = Scheduler()
    s.focus("a")
    s.add(Line("b", "db", "Done.", at=-1e9))
    take(s)
    s.focus("b")
    assert s.next(timeout=0) is None
    assert s.replay("b")
    assert take(s).text == "Done."


def test_blur_kept_while_app_in_front_stays_current_until_leave():
    s = Scheduler()
    s.focus("a")
    s.blur("a", keep=True)
    s.add(Line("a", "web", "Still mine."))
    assert not take(s).background
    s.leave()
    s.add(Line("a", "web", "Now away."))
    assert take(s).background


def test_current_tab_joins_waiting_lines_of_one_tone():
    s = Scheduler()
    s.focus("a")
    s.add(Line("a", "web", "One.", "calm"))
    s.add(Line("a", "web", "Two.", "calm"))
    s.add(Line("a", "web", "Careful.", "concerned"))
    assert take(s).text == "One. Two."
    assert take(s).text == "Careful."


def test_background_off_keeps_other_tabs_quiet_until_focus():
    s = Scheduler()
    s.background = False
    s.focus("a")
    s.add(Line("b", "repo", "Done with the fix.", priority="low"))
    s.add(Line("c", "repo", "Deploy failed.", priority="urgent"))
    assert [l.tab for l in s.pending] == ["c"]
    s.focus("b")
    assert s.pending[0].tab == "b" and s.pending[0].full


def test_background_off_holds_a_line_queued_before_focus_moved():
    s = Scheduler()
    s.background = False
    s.focus("a")
    s.add(Line("a", "repo", "Done with the fix."))
    s.focus("b")
    assert s.next(timeout=0) is None
    assert "a" in s.unheard


def test_a_preview_leaves_replay_and_the_chime_alone():
    s = Scheduler()
    s.focus("a")
    s.add(Line("a", "repo", "All done."))
    s.done(s.next(timeout=0))
    s.preview(Line("preview", "", "Hi.", speaker="serena"))
    u = s.next(timeout=0)
    assert (u.tab, u.speaker, u.new_session) == ("preview", "serena", False)
    assert s.last_tab == "a"
    assert s.replay(None)


def test_leave_spares_a_hold_that_landed_after_the_check():
    s = Scheduler()
    s.focus("a")
    s.blur("a", keep=True, app="com.apple.Terminal")
    seen = (s.blurred, s.held_app)
    s.focus("b")
    s.blur("b", keep=True, app="com.anthropic.claudefordesktop")
    s.leave(*seen)
    assert s.current_tab == "b"


def test_back_reads_what_was_missed_while_the_app_was_behind():
    s = Scheduler()
    s.focus("app:s1")
    s.blur("app:s1", keep=True, app="com.anthropic.claudefordesktop")
    s.leave("app:s1", "com.anthropic.claudefordesktop")
    s.add(Line("app:s1", "web", "Tests pass. The PR is open."))
    assert take(s).background
    s.back("app:s1", "com.anthropic.claudefordesktop")
    assert s.current_tab == "app:s1"
    assert s.held_app == "com.anthropic.claudefordesktop"


def test_back_spares_a_tab_focused_while_the_app_was_behind():
    s = Scheduler()
    s.focus("app:s1")
    s.blur("app:s1", keep=True, app="com.anthropic.claudefordesktop")
    s.leave("app:s1", "com.anthropic.claudefordesktop")
    s.focus("b")
    assert s.left is None
    assert not s.back("app:s1", "com.anthropic.claudefordesktop")
    assert s.current_tab == "b"


def test_a_terminal_tab_is_not_brought_back_by_its_app():
    s = Scheduler()
    s.focus("a")
    s.blur("a", keep=True)
    s.leave()
    assert s.left is None
