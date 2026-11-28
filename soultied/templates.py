"""Pre-approved warm templates.

These are the safety net: when the AI is off, slow, over budget, or writes something
off-brand, the machine sends one of these instead. Every template passes the linter
(see tests/test_linter.py), so the fallback can never be off-brand.

Fill-ins use str.format with named fields. No real names: the product fills the
person's display name in the app; we only ever store mock IDs.
"""
from __future__ import annotations

from . import config

# ---- Stage 2 · SEAT: what the partner sees before saying yes ------------------
INVITE_PREVIEW = {
    "reddit": (
        "Someone who misses you made the two of you a little place on Soultied. "
        "It's a pixel living room with your two characters on one couch, a short letter to open each day, "
        "and a wall for notes and doodles. Tap to take the second seat (your spot on the couch). "
        "It's free, there's no card, and it opens in your browser."
    ),
    "search": (
        "Your movie night is set up. Soultied plays YouTube in sync for both of you in the browser, "
        "and Netflix or Prime Video with the browser extension, with chat on the side. "
        "Tap to take the second seat (your spot on the couch) and press play together. Free to start."
    ),
    "instagram": (
        "A cosy pixel room is waiting for you: two characters on one couch, a fire that grows with the days "
        "you both show up, and a pet you raise together. Tap to take the second seat (your spot on the couch). "
        "Free, no card."
    ),
    "product_hunt": (
        "You've been invited to a shared room on Soultied, a home for two people who live apart. "
        "Inside: a daily letter of quick questions, games for two, and watch parties on shows you already pay for. "
        "Tap to take the second seat (your spot in the room). Free to start."
    ),
    "direct": (
        "Someone made a little place just for the two of you. One couch, a letter a day, "
        "and movie nights however far apart you are. Tap to take the second seat (your spot on the couch)."
    ),
}

SHARE_TEXT = {
    "whatsapp": "I made us a little room on Soultied. Our two characters on one couch, a letter a day, and movie nights. Your seat's waiting: {link}",
    "imessage": "Made us a tiny room on Soultied. One couch, a letter a day, movie nights. Come sit with me: {link}",
    "instagram": "Made us a little pixel room on Soultied. Your spot on the couch is free: {link}",
    "email": "I made us a little room on Soultied. Our two characters share one couch, there's a letter to open each day, and we can do movie nights. Your seat's waiting: {link}",
    "default": "I made us a little room on Soultied. One couch, a letter a day, movie nights. Your seat's waiting: {link}",
}

# Nudges go to the person who built the room (they signed up and consented).
# We never message the invited partner: they haven't asked us for anything yet.
WAITING_NUDGE = {
    6: ("push", "Still saving a seat",
        "Your room is ready, and the second seat (your person's spot) is still empty. Want to send the invite again? It's one tap."),
    24: ("email", "Your room is ready for two",
         "You built a place for two yesterday, and the second seat (your person's spot on the couch) is still free.\n\n"
         "What helps most: send the link when you're already chatting, so they can open it straight away. "
         "{source_tip}\n\nHere's a message you can paste, or change to sound like you:\n\n\"{share}\""),
    48: ("push", "The room keeps",
         "If tonight isn't the night, that's okay. The room keeps. Tip: open the invite together on a call and sit down on the couch at the same time."),
}

SOURCE_TIP = {
    "reddit": "Tell them it's a room for just the two of you, with a letter to open each day.",
    "search": "Mention the movie night: they can join from their browser without installing anything for YouTube.",
    "instagram": "Send them the room itself. People say yes to the couch, not the feature list.",
    "product_hunt": "Tell them what you'd do first in it: a letter tonight, a movie at the weekend.",
    "direct": "Tell them which show you'd watch first.",
}

# ---- Stage 2 · first-week ritual (to both partners) ----------------------------
RITUAL = {
    "first_letter": ("push", "Your first letter",
                     "Your first letter is here: a few quick cards to tap through, then you see how your person answered."),
    "movie_live": ("push", "Movie night?",
                   "You're both free {local_time}. YouTube syncs free, or use one of 3 free Netflix or Prime Video nights."),
    "game_live": ("push", "A game for two",
                  "You're both around {local_time}. Try a game for two: it takes about ten minutes."),
    "fire": ("push", "Day 3 together",
             "The fire in your room grows a little every day you both show up. Day 3 tonight."),
    "async_plan": ("push", "A week that fits two clocks",
                   "Your days barely overlap this week, so here's a plan that doesn't need you online together: "
                   "open the day's letter whenever it suits, leave a voice note on the wall, and add a doodle for them to wake up to."),
    "async_voice": ("push", "Leave a voice note",
                    "A ten-second voice note on the wall is a nice thing to wake up to. They'll hear it on their morning."),
    # week-2 bridge: the second leak is couples who don't come back together in week 2
    "week_one": ("push", "One week on the same couch",
                 "One week on the same couch. The fire (it grows each day you both show up) is at day {streak}. Today's letter is a longer one."),
    "week_one_quiet": ("push", "One week on the same couch",
                       "One week on the same couch. Today's letter is a longer one, if you both have a few minutes."),
    "movie_two": ("push", "Movie night number two?",
                  "Movie night number two? You're both free {local_time}."),
    "async_week2": ("push", "Week two, two clocks",
                    "A week-two idea: swap voice notes. Record one before bed and they'll hear it with their morning."),
    "streak_save": ("push", "Keep the fire going",
                    "Your person was in the room today. The fire grows each day you both show up, and one tap on today's letter keeps it going."),
    "async_doodle": ("push", "A doodle for later",
                     "Draw something small on the wall. It'll be the first thing they see when they open the room."),
}

# ---- Stage 3 · KEEP & GROW ------------------------------------------------------
LIMIT_COPY = {
    "movie_nights": "That was your fourth movie night this month, and the free plan includes three.",
    "escape_room": "You finished the free escape room together, and the next three are in Plus.",
    "camera_voice": "You tried to turn on cameras during a watch party, which is part of Plus.",
}
PLUS_GAIN = {
    "movie_nights": "Plus gives you as many Netflix and Prime Video nights as you like, with cameras and voice while you watch.",
    "escape_room": "Plus opens all four escape rooms (each of you sees half the clues) and all 14 games.",
    "camera_voice": "Plus lets you see and hear each other while you watch, and adds karaoke night.",
}


def plus_offer(limit: str, country: str) -> tuple[str, str, str]:
    region = "IN" if country == "IN" else "GLOBAL"
    p = config.PRICING[region]
    body = (f"{LIMIT_COPY.get(limit, LIMIT_COPY['movie_nights'])} {PLUS_GAIN.get(limit, PLUS_GAIN['movie_nights'])} "
            f"One of you pays, you both get it: {p['monthly']} or {p['yearly']}. {p['how']} {config.REFUND_LINE}")
    return "email", "One of you pays, you both get it", body


WIN_BACK = ("push", "A quiet week",
            "It's been a quiet week in your room. No pressure at all. Today's letter is a short one, if you'd like to say hi.")
REFERRAL = ("email", "Know another couple far apart?",
            "Seven days of the fire in a row (that's your streak of days you both showed up). "
            "If you know another couple who live apart, you can send them a room of their own. They start free, like you did.")

# ---- Stage 1 · FIND ---------------------------------------------------------------
REPLY_FALLBACK = {
    "going_ldr": ("The first few weeks apart are the strangest. What helped a lot of couples I've talked to: "
                  "a small daily thing you both do (a question each, a photo), and one fixed night a week for a call or a film, "
                  "picked in both your time zones so nobody's up at 3 AM. Writing the reunion date somewhere you both see helps too."),
    "watch_together": ("For watching together: YouTube is easiest, since lots of tools sync it for free. "
                       "For Netflix or Prime Video, a browser extension that syncs play and pause works best on a laptop, "
                       "and you each need your own account. Pick a time that's evening for both of you, start a call, and press play on 3."),
    "missing": ("That ache is so normal, especially in the first months. Small rituals help more than big gestures: "
                "a note they'll wake up to, a song you both play at the same time, a countdown to the next visit."),
}
FOUNDER_DISCLOSURE = ("Full disclosure: I make Soultied, a shared room for long-distance couples, "
                      "which does the movie-night part for {services}. Happy to share it if it's useful, no pressure.")
