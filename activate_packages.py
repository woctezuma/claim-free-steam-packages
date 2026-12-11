import asyncio
import json
import logging
import random
import re
import sys
import time
from typing import Any

import requests
from ASF import IPC
from tqdm import tqdm

logging.basicConfig(
    filename="logging.txt",
    filemode="w",
    format="%(asctime)s,%(msecs)d %(name)s %(levelname)s %(message)s",
    datefmt="%H:%M:%S",
    level=logging.WARNING,
)

log = logging.getLogger("urbanGUI")

DEFAULT_PACKAGE_LIST_URL = (
    "https://raw.githubusercontent.com/Luois45/claim-free-steam-packages/"
    "auto-update/package_list.txt"
)
DEFAULT_ACTIVATION_DELAY = 74


def load_config() -> dict[str, Any]:
    try:
        with open("config.json", encoding="utf8") as file:
            loaded_config = json.load(file)
            return loaded_config
    except FileNotFoundError:
        return create_config()
    except json.decoder.JSONDecodeError:
        print(
            "Config file is not valid JSON. Please delete the config file and run the script again.",
        )
        sys.exit(0)


def get_username_input_sentence() -> str:
    sentence = "Enter your steam username to download IDs of owned games to skip them when activating packages."
    sentence += "\nIf you don't want to enter your username just leave it empty and press enter."
    sentence += "\nThe steam username is the username in the url when opening your steam profile."
    sentence += "\nexample: https://steamcommunity.com/id/Louis_45/ \u2192 Louis_45 is the steam username"
    sentence += "\nYour Steam username:"
    return sentence


def create_config() -> dict[str, Any]:
    my_config: dict[str, Any] = {
        "IPC": {
            "host": "http://localhost:1242",
            "password": "your IPC password",
            "accounts": ["ASF"],
        },
        "STEAM": {"username": "your STEAM username"},
        "repeat_hour_delay": "2",
        "package_list_url": DEFAULT_PACKAGE_LIST_URL,
        "activation_delay_seconds": str(DEFAULT_ACTIVATION_DELAY),
    }
    my_config["IPC"]["host"] = input("Enter your ArchiSteamFarm host address: ")
    my_config["IPC"]["password"] = input("Enter your ArchiSteamFarm host password: ")
    my_config["STEAM"]["username"] = input(get_username_input_sentence())
    log.debug("Saving config file")
    with open("config.json", "w", encoding="utf8") as file:
        file.write(json.dumps(my_config))
    log.debug("Saved config file")
    return my_config


config = load_config()


def fetch_package_list(url: str) -> list[str]:
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        package_list = response.text.split(",")
        print(f"Downloaded repo package list with {len(package_list)} free packages.")
        return package_list
    except requests.RequestException as e:
        print(f"Failed to download package list: {e}")
        sys.exit(1)


def fetch_owned_games(steam_username: str) -> str:
    try:
        response = requests.get(
            f"https://steamcommunity.com/id/{steam_username}/games/?tab=all",
            timeout=30,
        )
        response.raise_for_status()
        html = response.text
        regex = re.compile(r'"appid":(\d+),')
        results_list = regex.findall(html)
        log.info(
            "Fetched %s packages to activated_packages.txt using Steam Username",
            len(results_list),
        )
        return "".join(result + "," for result in results_list)
    except requests.RequestException as e:
        log.warning("Failed to fetch owned games for %s: %s", steam_username, e)
        return ""


def load_activated_packages() -> list[str]:
    try:
        with open("activated_packages.txt", encoding="utf8") as file:
            return file.read().split(",")
    except FileNotFoundError:
        with open("activated_packages.txt", "w", encoding="utf8") as file:
            log.info("Created activated_packages file")
            steam_username = config["STEAM"]["username"]
            if steam_username not in {"", "your STEAM username"}:
                file.write(fetch_owned_games(steam_username))
        with open("activated_packages.txt", encoding="utf8") as file:
            return file.read().split(",")


async def activate_packages(asf: IPC, tries: int) -> bool:
    url = config.get("package_list_url", DEFAULT_PACKAGE_LIST_URL)
    package_list = fetch_package_list(url)
    activated_packages = load_activated_packages()

    apps = [app for app in package_list if app not in activated_packages]
    random.shuffle(apps)

    activated_package = False
    activation_delay = int(
        config.get("activation_delay_seconds", DEFAULT_ACTIVATION_DELAY)
    )

    if len(apps) > 0:
        print(
            f"Out of {len(package_list)} known free packages, {len(apps)} are not owned. Beginning activation.",
        )

        for app in tqdm(apps, desc=f"{tries} attempt: Activating licenses"):
            cmd = "!addlicense " + ",".join(config["IPC"]["accounts"]) + " app/" + app
            resp = await asf.Api.Command.post(body={"Command": cmd})

            if resp.success:
                log.info(resp.result.replace("\r\n", ""))
                success_codes = ["Items:", "Aktivierte IDs:"]

                if any(x in resp.result for x in success_codes):
                    activated_package = True
                    with open("activated_packages.txt", "a", encoding="utf8") as file:
                        file.write(app + ",")
            else:
                log.info("Error: %s", resp.message)
            time.sleep(activation_delay)
    else:
        print(
            f"Out of {len(package_list)} known free packages, all are already activated. Skipping activation phase.",
        )

    delay = int(config["repeat_hour_delay"]) * 3600
    print(
        f"Waiting {config['repeat_hour_delay']} hours to check for new free packages.",
    )
    for _ in tqdm(range(delay), desc="waiting..."):
        time.sleep(1)
    return activated_package


async def main() -> None:
    async with IPC(
        ipc=config["IPC"]["host"],
        password=config["IPC"]["password"],
    ) as asf:
        tries = 0
        while True:
            tries += 1
            activated_package = await activate_packages(asf, tries)
            if activated_package:
                break


loop = asyncio.get_event_loop()
loop.run_until_complete(main())
loop.close()
