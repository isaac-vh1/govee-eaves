"""Check two streaming behaviours on real lights, without Home Assistant.

    python3 scripts/stream_check.py 192.168.1.50

Run it on a computer on the same network as the lights, with LAN Control on, standing
where you can see the lights. It asks what you see and prints a summary at the end.

A. Does "stop streaming" put the lights back to what they showed before?
B. Does a streamed picture stay without being resent (hold: false), and if not, how long
   does it last?
"""

from __future__ import annotations

import importlib.util
import socket
import sys
import time
from pathlib import Path

PROTOCOL = Path(__file__).resolve().parent.parent / "custom_components/govee_eaves/protocol.py"
spec = importlib.util.spec_from_file_location("govee_protocol", PROTOCOL)
protocol = importlib.util.module_from_spec(spec)
spec.loader.exec_module(protocol)

RED, BLUE, GREEN, WHITE = (255, 0, 0), (0, 0, 255), (0, 255, 0), (255, 255, 255)
GAP = 0.04


def main() -> None:
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: stream_check.py <lights IP> [bulb count, default 72]")
    host = sys.argv[1]
    count = int(sys.argv[2]) if len(sys.argv) == 3 else 72
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(message: bytes, times: int = 1) -> None:
        for _ in range(times):
            sock.sendto(message, (host, protocol.COMMAND_PORT))
            time.sleep(GAP)

    def enter_stream() -> None:
        send(protocol.turn_message(True), 2)
        send(protocol.razer_message(protocol.RAZER_ON), 3)

    def frame(colors, times: int = 2) -> None:
        send(protocol.razer_message(protocol.razer_frame(protocol.expand_pattern(colors, count))), times)

    def stop() -> None:
        send(protocol.razer_message(protocol.RAZER_OFF), 5)

    def ask(question: str) -> str:
        return input(f"\n{question}\n> ").strip()

    results: dict[str, str] = {}

    print(f"Lights at {host}, {count} bulbs.")
    print("Close the Govee app's live screens first, so it doesn't send anything meanwhile.")

    # --- A --------------------------------------------------------------------------------
    before = ask(
        "TEST A. In the Govee app, set the lights to something easy to recognise, such as "
        "solid purple or a slow scene.\nType what you set (e.g. 'purple'), then press Enter."
    )
    enter_stream()
    frame([RED, BLUE])
    results["A: streamed frame visible"] = ask(
        "Do you see bulbs alternating red, blue? (y/n)"
    )
    stop()
    results["A: before streaming"] = before
    results["A: after stream_stop"] = ask(
        "Streaming stopped. What do the lights show now?\n"
        f"  1 = back to what they were ({before})\n"
        "  2 = red/blue stays\n"
        "  3 = something else (describe it)"
    )

    # --- B --------------------------------------------------------------------------------
    ask("TEST B. Press Enter to send ONE green/white picture and then stop sending.")
    enter_stream()
    frame([GREEN, WHITE])
    start = time.monotonic()
    answer = ask(
        "Picture sent, nothing more will be sent. Watch the lights.\n"
        "Press Enter the moment they change away from green/white.\n"
        "If they still show green/white after at least 3 minutes, type 'still' and Enter."
    )
    elapsed = time.monotonic() - start
    results["B: frame without keep-alive"] = (
        f"still showing after {elapsed:.0f} s" if answer.lower().startswith("s")
        else f"changed after {elapsed:.1f} s ({answer or 'no note'})"
    )
    if not answer.lower().startswith("s"):
        results["B: what it changed to"] = ask("What did it change to?")

    stop()
    results["B: after stream_stop"] = ask("Streaming stopped again. What do the lights show now?")

    print("\n--- Paste this back into the chat ---")
    for key, value in results.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
