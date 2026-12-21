import asyncio
import getpass
import json
import logging
import os
import random
import re
import sys
from typing import Any

import requests
from ASF import IPC
from tqdm import tqdm

log = logging.getLogger(__name__)

DEFAULT_PACKAGE_LIST_URL = (
    "https://raw.githubusercontent.com/Luois45/claim-free-steam-packages/"
    "auto-update/package_list.txt"
)
DEFAULT_ACTIVATION_DELAY = 74
CONFIG_FILE = "config.json"
ACTIVATED_PACKAGES_FILE = "activated_packages.txt"
LOGGING_FILE = "logging.txt"


def load_config() -> dict[str, Any]:
    try:
        with open(CONFIG_FILE, encoding="utf8") as file:
            loaded_config = json.load(file)
            return loaded_config
    except FileNotFoundError:
        return create_config()
    except json.decoder.JSONDecodeError:
        print(
            "Config file is not valid JSON. Please delete the config file and run the script again.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None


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
            "accounts": ["ASF"],
        },
        "STEAM": {"username": "your STEAM username"},
        "repeat_hour_delay": "2",
        "package_list_url": DEFAULT_PACKAGE_LIST_URL,
        "activation_delay_seconds": str(DEFAULT_ACTIVATION_DELAY),
    }
    my_config["IPC"]["host"] = input("Enter your ArchiSteamFarm host address: ")
    my_config["STEAM"]["username"] = input(get_username_input_sentence())
    log.debug("Saving config file")
    with open(CONFIG_FILE, "w", encoding="utf8") as file:
        file.write(json.dumps(my_config))
    log.debug("Saved config file")
    return my_config


def get_ipc_password() -> str:
    password = os.environ.get("ASF_IPC_PASSWORD")
    if password:
        return password
    return getpass.getpass("Enter your ArchiSteamFarm host password: ")


def parse_package_list(value: str) -> list[str]:
    return [
        package for package in (item.strip() for item in value.split(",")) if package
    ]


def fetch_package_list(url: str) -> list[str]:
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        package_list = parse_package_list(response.text)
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


def load_activated_packages(steam_username: str) -> list[str]:
    try:
        with open(ACTIVATED_PACKAGES_FILE, encoding="utf8") as file:
            return parse_package_list(file.read())
    except FileNotFoundError:
        owned_games = ""
        if steam_username not in {"", "your STEAM username"}:
            owned_games = fetch_owned_games(steam_username)
        with open(ACTIVATED_PACKAGES_FILE, "w", encoding="utf8") as file:
            file.write(owned_games)
        log.info("Created activated_packages file")
        return parse_package_list(owned_games)


def record_activated_package(package: str) -> None:
    with open(ACTIVATED_PACKAGES_FILE, "a", encoding="utf8") as file:
        file.write(package + ",")


async def activate_packages(asf: IPC, tries: int, config: dict[str, Any]) -> bool:
    url = config.get("package_list_url", DEFAULT_PACKAGE_LIST_URL)
    package_list = fetch_package_list(url)
    activated_packages = load_activated_packages(config["STEAM"]["username"])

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
                    record_activated_package(app)
            else:
                log.info("Error: %s", resp.message)
            await asyncio.sleep(activation_delay)
    else:
        print(
            f"Out of {len(package_list)} known free packages, all are already activated. Skipping activation phase.",
        )

    delay = int(config["repeat_hour_delay"]) * 3600
    print(
        f"Waiting {config['repeat_hour_delay']} hours to check for new free packages.",
    )
    await asyncio.sleep(delay)
    return activated_package


async def main(config: dict[str, Any], password: str) -> None:
    async with IPC(
        ipc=config["IPC"]["host"],
        password=password,
    ) as asf:
        tries = 0
        while True:
            tries += 1
            activated_package = await activate_packages(asf, tries, config)
            if activated_package:
                break


def run() -> None:
    logging.basicConfig(
        filename=LOGGING_FILE,
        filemode="w",
        format="%(asctime)s,%(msecs)d %(name)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
        level=logging.INFO,
    )
    config = load_config()
    password = get_ipc_password()
    asyncio.run(main(config, password))


if __name__ == "__main__":
    run()
