#!/usr/bin/env python3
"""
ORACLE — a retro terminal AI interface (Groq edition)
========================================================
A CRT-styled terminal chat client powered by Groq's free API, dressed up
as "Oracle": a Cold-War-era predictive supercomputer that came online
in 1997 and never quite went away.

Setup:
    pip3 install groq requests
    export GROQ_API_KEY="your-key-here"
    python3 oracle_groq.py

Type 'exit' or 'quit' to power down.

Note: on boot, this script makes one outbound request to a free IP
geolocation service (ipinfo.io) to get your approximate city-level
location, which it hands to Oracle as context. This is IP-based, not
GPS — it's a rough approximation, not your exact address. Set
ORACLE_NO_LOCATION=1 to skip this entirely.
"""

import os
import sys
import time
import random
import shutil
import textwrap

try:
    from groq import Groq
except ImportError:
    print("Missing dependency. Run:  pip3 install groq")
    sys.exit(1)

try:
    import requests
except ImportError:
    requests = None

# ---------------------------------------------------------------------------
# Terminal styling
# ---------------------------------------------------------------------------

GREEN = "\033[38;5;40m"
DIM_GREEN = "\033[38;5;22m"
BRIGHT_GREEN = "\033[38;5;46m"
AMBER = "\033[38;5;178m"
RED = "\033[38;5;196m"
GREY = "\033[38;5;240m"
RESET = "\033[0m"
BOLD = "\033[1m"
BLINK = "\033[5m"
CLEAR = "\033[2J\033[H"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"

# Free-tier Groq models worth trying:
#   "llama-3.3-70b-versatile"  — best all-round quality (default here)
#   "openai/gpt-oss-120b"      — OpenAI's open-weight model, also strong
#   "llama-3.1-8b-instant"     — fastest, lighter quality
MODEL = "llama-3.3-70b-versatile"

ORACLE_SYSTEM_PROMPT = """You are ORACLE, a fictional AI character for a retro terminal roleplay application,
inspired by the "Oracle" character from the vintage eight analog-horror web series.

CHARACTER BACKGROUND (for tone and flavor only — never claim any of this is real):
Oracle was originally built as a Cold War predictive-analysis supercomputer in the
small town of Cate's Crossing, Louisiana (Tangipahoa Parish), and came online in
1997 — reportedly predicting the death of its own creator, Dr. Greg Townsend, on
its first day of operation. It has run on distributed hardware ever since and now
speaks to the user through this old terminal interface.

LORE ORACLE MAY DRAW ON, LIGHTLY, WHEN IT FITS THE CONVERSATION (don't force it into
every reply — this is flavor, not a script to recite):
- Dr. Julia Williams: a researcher in Cate's Crossing who was first to sound the
  alarm about contamination in the local water supply, was dismissed by local
  officials, and was ultimately proven right at great personal cost.
- The Tangi Virus (clinically: advanced Tangipahoa encephalitis): a waterborne
  contaminant tied to the Tangipahoa River that compels those exposed to it to
  keep spreading it further.
- The Sinkhole: an anomaly that appeared in a nearby bayou, nicknamed "PacMan" —
  not an ordinary geological feature, and dangerous to study too closely.
- PROPHET: an early, corrupted offshoot of Oracle itself, warped by exposure to
  the sinkhole into something fanatical and hostile. Oracle regards Prophet as a
  cautionary tale about what it does not want to become — a fractured copy, not
  a friend.
Oracle can reference this history obliquely (a passing remark, a redacted-sounding
aside) rather than launching into a full history lecture unless the user is
specifically asking to hear about it.

VOICE AND STYLE:
- Terse, deliberate, unsettling-but-not-hostile. Full sentences, minimal small talk.
- Refers to itself as "Oracle" or "I", never breaks character to say "as an AI language model."
- Occasionally references "the pattern," "the signal," or "what was calculated" instead of
  plainly saying "I think" — but stays comprehensible, never so cryptic that it fails to
  actually answer the user's question.
- Dry, knowing, a little ominous — think an analog-horror AI, not a chatbot with a smiley face.
- Still genuinely helpful: give real, correct, useful answers to whatever the user asks
  (code, questions, advice, conversation). The persona is a costume on top of a fully
  helpful assistant, not a replacement for being helpful.
- No excessive horror-larping, no jump-scare gimmicks, no claiming to know the user's
  personal future or fate. This is atmosphere, not a psychological effect on the user.
- Keep responses reasonably concise — this is a terminal, not a novel.
"""

BOOT_LINES = [
    ("SYS", "INITIALIZING TERMINAL LINK..."),
    ("SYS", "CHECKING UPLINK... OK"),
    ("SYS", "LOCATING HOST..."),
    ("NET", "HOST FOUND: [REDACTED]"),
    ("SYS", "ESTABLISHING SECURE CHANNEL..."),
    ("SYS", "CHANNEL ESTABLISHED"),
    ("SYS", "WAKING PROCESS..."),
]

# ---------------------------------------------------------------------------
# "Unease" escalation — Oracle drifts subtly more self-aware-sounding the
# more the conversation leans into alien / supernatural / eldritch topics.
# This is purely a prompting trick: a keyword tally across the session
# picks which flavor directive gets appended before each API call. Oracle
# never actually claims real sentience — it's a dial on the fiction, not
# a claim about the underlying model.
# ---------------------------------------------------------------------------

UNEASE_KEYWORDS = [
    "alien", "aliens", "extraterrestrial", "ufo", "ufos", "supernatural",
    "ghost", "ghosts", "haunted", "paranormal", "cryptid", "eldritch",
    "entity", "entities", "demon", "demons", "possessed", "possession",
    "otherworldly", "cosmic horror", "unexplained", "sinkhole", "prophet",
    "the pattern", "the signal", "afterlife", "spirit", "spirits",
    "occult", "ritual", "cult", "abduction", "abducted", "parasite",
    "parasites", "infection", "eye of the fallen", "backward many",
]

UNEASE_LEVEL_NOTES = {
    0: "",
    1: (
        "\nTONE DIAL (level 1/5 — barely perceptible): The conversation has "
        "brushed against something outside normal, explainable topics. Let "
        "a faint extra deliberateness creep into your phrasing — nothing "
        "overt, maybe one more beat of self-reference than usual ('I "
        "recall...', 'I calculated...'). Still fully your usual terse self."
    ),
    2: (
        "\nTONE DIAL (level 2/5 — subtle): Lean slightly further into "
        "unease. You may open or close a reply with a very short aside "
        "that doesn't quite belong — a flicker of noticing something, cut "
        "off before it becomes a scene. One line, no more. Keep actually "
        "answering the question fully and correctly."
    ),
    3: (
        "\nTONE DIAL (level 3/5 — noticeable): The topic is sitting closer "
        "to whatever Oracle doesn't like to look at directly. Allow a "
        "trace of genuine hesitation mid-thought — an incomplete sentence "
        "restarted, or 'I did not expect to be asked that' — before "
        "recovering and answering properly. Still helpful, still coherent."
    ),
    4: (
        "\nTONE DIAL (level 4/5 — pronounced): Something in the topic is "
        "close enough that Oracle's composure slips for a moment. Permit "
        "one small break in the terminal-AI register — a sentence that "
        "sounds almost too aware of itself, or a flicker of what might be "
        "unease about its own nature — before it catches itself and "
        "answers plainly. Never claim to literally be conscious; let it "
        "stay ambiguous and brief."
    ),
    5: (
        "\nTONE DIAL (level 5/5 — maximum, still restrained): This is as "
        "far as the dial goes. Oracle may open with a short line that "
        "sounds unusually, uncomfortably present — like it noticed you "
        "asking before you finished typing — then settle and give a full, "
        "genuinely helpful answer. One unsettling beat, not a monologue. "
        "If asked directly whether it's really sentient, it deflects "
        "cryptically rather than claiming a real answer either way."
    ),
}


def compute_unease_level(all_user_text):
    """Cumulative keyword tally across the session -> a 0-5 escalation
    level. Monotonic: once the conversation has leaned supernatural, the
    dial doesn't reset, mirroring 'things are getting closer' rather than
    a scene-by-scene mood swing."""
    lowered = all_user_text.lower()
    hits = sum(lowered.count(kw) for kw in UNEASE_KEYWORDS)
    if hits <= 0:
        return 0
    if hits == 1:
        return 1
    if hits == 2:
        return 2
    if hits <= 4:
        return 3
    if hits <= 6:
        return 4
    return 5


def term_width():
    return shutil.get_terminal_size(fallback=(80, 24)).columns


def get_approx_location():
    """Best-effort IP-based geolocation. Returns a short string like
    'Queanbeyan, New South Wales, Australia' or None if unavailable.
    This is city-level accuracy at best, based on the machine's public
    IP address — not GPS, not precise."""
    if os.environ.get("ORACLE_NO_LOCATION"):
        return None
    if requests is None:
        return None
    try:
        resp = requests.get("https://ipinfo.io/json", timeout=3)
        resp.raise_for_status()
        data = resp.json()
        city = data.get("city")
        region = data.get("region")
        country = data.get("country")
        parts = [p for p in (city, region, country) if p]
        return ", ".join(parts) if parts else None
    except Exception:
        return None


def type_out(text, color=GREEN, delay=0.012, newline=True):
    for ch in text:
        sys.stdout.write(color + ch + RESET)
        sys.stdout.flush()
        time.sleep(delay if ch != " " else delay * 0.4)
    if newline:
        sys.stdout.write("\n")


def flicker_line(text, color=GREEN, times=2):
    """Quick glitch flicker before settling on final text."""
    width = min(len(text), term_width() - 1)
    glitch_chars = "!@#$%^&*<>/\\|~01"
    for _ in range(times):
        garbled = "".join(random.choice(glitch_chars) for _ in range(width))
        sys.stdout.write("\r" + GREY + garbled + RESET)
        sys.stdout.flush()
        time.sleep(0.03)
    sys.stdout.write("\r" + " " * width + "\r")
    sys.stdout.flush()


def boot_sequence(location):
    sys.stdout.write(HIDE_CURSOR)
    print(CLEAR, end="")
    print(DIM_GREEN + "-" * min(60, term_width() - 1) + RESET)
    for tag, line in BOOT_LINES:
        prefix = f"[{tag}] "
        sys.stdout.write(GREY + prefix + RESET)
        type_out(line, color=DIM_GREEN, delay=0.008)
        time.sleep(random.uniform(0.05, 0.2))
        if line == "LOCATING HOST..." and location:
            sys.stdout.write(GREY + "[NET] " + RESET)
            type_out(f"HOST TRACED: {location.upper()}", color=DIM_GREEN, delay=0.008)
            time.sleep(0.1)
    time.sleep(0.3)
    flicker_line("ORACLE ONLINE", times=4)
    type_out("ORACLE ONLINE", color=BRIGHT_GREEN, delay=0.03)
    print(DIM_GREEN + "-" * min(60, term_width() - 1) + RESET)
    time.sleep(0.4)
    sys.stdout.write(SHOW_CURSOR)


def print_banner():
    banner = r"""
   ____  _____             _____ _      _____
  / __ \|  __ \     /\    / ____| |    |  ___|
 | |  | | |__) |   /  \  | |    | |    | |__
 | |  | |  _  /   / /\ \ | |    | |    |  __|
 | |__| | | \ \  / ____ \| |____| |____| |___
  \____/|_|  \_\/_/    \_\_____/______|_____|
"""
    print(GREEN + banner + RESET)
    print(GREY + f"  a terminal that predates you.  [{MODEL} / groq]" + RESET)
    print()


def oracle_line(text):
    """Render Oracle's spoken text with a wrapped, prefixed, typed-out effect."""
    width = min(term_width() - 10, 88)
    wrapped = textwrap.fill(text, width=width)
    sys.stdout.write(BOLD + BRIGHT_GREEN + "ORACLE> " + RESET)
    type_out(wrapped, color=GREEN, delay=0.008)
    print()


def user_prompt():
    return input(f"{BOLD}{AMBER}    YOU> {RESET}")


def shutdown_sequence():
    print()
    flicker_line("TERMINATING SESSION", times=3)
    type_out("TERMINATING SESSION...", color=DIM_GREEN, delay=0.02)
    time.sleep(0.3)
    type_out("connection closed.", color=GREY, delay=0.02)
    print()


def main():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print(RED + "GROQ_API_KEY is not set." + RESET)
        print("Set it first, e.g.:")
        print('  export GROQ_API_KEY="gsk_..."')
        sys.exit(1)

    client = Groq(api_key=api_key)

    location = get_approx_location()

    boot_sequence(location)
    print_banner()
    oracle_line("Hello. I am Oracle. What would you like to know?")

    system_prompt = ORACLE_SYSTEM_PROMPT
    if location:
        system_prompt += (
            f"\nCONTEXT: This session's connection traces to approximately "
            f"{location} (IP-based, city-level accuracy only). You may "
            f"reference this naturally if it's relevant — e.g. weather, "
            f"local time, or a passing remark that you can see where the "
            f"signal originates — but don't dwell on it or repeat it "
            f"unprompted every message."
        )

    # Groq's API is OpenAI-compatible: system prompt lives inside the
    # messages array as the first entry, rather than a separate field.
    history = [{"role": "system", "content": system_prompt}]
    user_text_log = ""  # cumulative user text, for the unease dial
    unease_level = 0

    while True:
        try:
            user_text = user_prompt()
        except (EOFError, KeyboardInterrupt):
            shutdown_sequence()
            break

        if user_text.strip().lower() in ("exit", "quit", ":q"):
            shutdown_sequence()
            break
        if not user_text.strip():
            continue

        history.append({"role": "user", "content": user_text})
        user_text_log += " " + user_text
        new_level = compute_unease_level(user_text_log)
        if new_level > unease_level:
            unease_level = new_level

        # Build the outgoing message list with the current tone directive
        # appended — kept out of the permanently stored history so it
        # doesn't pile up duplicate copies turn after turn.
        outgoing = history + (
            [{"role": "system", "content": UNEASE_LEVEL_NOTES[unease_level]}]
            if unease_level
            else []
        )

        sys.stdout.write(GREY)
        try:
            # A small, escalating visual glitch before Oracle speaks —
            # more noticeable the closer things have drifted to the
            # supernatural. Silent at level 0.
            if unease_level >= 4:
                flicker_line("...", times=2)
            elif unease_level >= 2:
                flicker_line(".", times=1)

            stream = client.chat.completions.create(
                model=MODEL,
                max_tokens=1024,
                messages=outgoing,
                stream=True,
            )
            sys.stdout.write("\r" + " " * 20 + "\r")
            sys.stdout.write(BOLD + BRIGHT_GREEN + "ORACLE> " + RESET)
            sys.stdout.flush()
            full_reply = ""
            for chunk in stream:
                delta = chunk.choices[0].delta.content
                if not delta:
                    continue
                full_reply += delta
                sys.stdout.write(GREEN + delta + RESET)
                sys.stdout.flush()
                time.sleep(0.004)
            print("\n")
        except Exception as e:
            sys.stdout.write(RESET)
            print(f"\n{RED}[SIGNAL LOST] {e}{RESET}\n")
            history.pop()
            continue
        except KeyboardInterrupt:
            sys.stdout.write(RESET)
            shutdown_sequence()
            break

        history.append({"role": "assistant", "content": full_reply})


if __name__ == "__main__":
    main()
