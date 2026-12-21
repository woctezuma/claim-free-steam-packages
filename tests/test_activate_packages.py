import json
import logging
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, mock_open, patch

import activate_packages


class PackageListTests(unittest.TestCase):
    def test_parse_package_list_strips_whitespace_and_empty_entries(self) -> None:
        self.assertEqual(
            activate_packages.parse_package_list(" 123, ,456,,"),
            ["123", "456"],
        )

    @patch("activate_packages.requests.get")
    def test_fetch_package_list_normalizes_response(self, get: MagicMock) -> None:
        response = MagicMock()
        response.text = " 123, ,456,,"
        get.return_value = response

        self.assertEqual(
            activate_packages.fetch_package_list("https://example.test/packages"),
            ["123", "456"],
        )
        get.assert_called_once_with("https://example.test/packages", timeout=30)
        response.raise_for_status.assert_called_once_with()

    def test_load_activated_packages_normalizes_file_contents(self) -> None:
        with patch("builtins.open", mock_open(read_data=" 123, ,456,,")):
            self.assertEqual(
                activate_packages.load_activated_packages(""),
                ["123", "456"],
            )


class ConfigTests(unittest.TestCase):
    def test_invalid_json_exits_with_error_status(self) -> None:
        with (
            patch("builtins.open", mock_open(read_data="{")),
            patch("builtins.print"),
            self.assertRaises(SystemExit) as raised,
        ):
            activate_packages.load_config()

        self.assertEqual(raised.exception.code, 1)

    def test_create_config_does_not_save_password(self) -> None:
        opened = mock_open()
        with (
            patch(
                "builtins.input",
                side_effect=["http://localhost:1242", "steam_user"],
            ),
            patch("builtins.open", opened),
        ):
            config = activate_packages.create_config()

        self.assertNotIn("password", config["IPC"])
        opened().write.assert_called_once()
        written_config = opened().write.call_args.args[0]
        self.assertNotIn("password", written_config)
        self.assertEqual(json.loads(written_config), config)

    def test_password_comes_from_environment_when_available(self) -> None:
        with (
            patch.dict(os.environ, {"ASF_IPC_PASSWORD": "test-password"}),
            patch("activate_packages.getpass.getpass") as prompt,
        ):
            self.assertEqual(
                activate_packages.get_ipc_password(),
                "test-password",
            )
        prompt.assert_not_called()

    def test_password_is_prompted_for_without_environment_variable(self) -> None:
        with (
            patch.dict(os.environ, {}, clear=True),
            patch(
                "activate_packages.getpass.getpass",
                return_value="test-password",
            ) as prompt,
        ):
            self.assertEqual(
                activate_packages.get_ipc_password(),
                "test-password",
            )
        prompt.assert_called_once_with("Enter your ArchiSteamFarm host password: ")


class RunTests(unittest.TestCase):
    def test_run_configures_info_logging_and_starts_main(self) -> None:
        config = {"IPC": {"host": "http://localhost:1242"}}
        with (
            patch("activate_packages.logging.basicConfig") as basic_config,
            patch(
                "activate_packages.load_config",
                return_value=config,
            ) as load_config,
            patch(
                "activate_packages.get_ipc_password",
                return_value="test-password",
            ) as get_password,
            patch(
                "activate_packages.main",
                new_callable=MagicMock,
                return_value="coroutine",
            ) as main,
            patch("activate_packages.asyncio.run") as asyncio_run,
        ):
            activate_packages.run()

        self.assertEqual(basic_config.call_args.kwargs["level"], logging.INFO)
        load_config.assert_called_once_with()
        get_password.assert_called_once_with()
        main.assert_called_once_with(config, "test-password")
        asyncio_run.assert_called_once_with("coroutine")


class ActivationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.config = {
            "IPC": {
                "host": "http://localhost:1242",
                "accounts": ["ASF"],
            },
            "STEAM": {"username": ""},
            "repeat_hour_delay": "0",
            "package_list_url": "https://example.test/packages",
            "activation_delay_seconds": "74",
        }

    async def test_activation_uses_async_sleeps(self) -> None:
        response = SimpleNamespace(
            success=True,
            result="Items: 123",
            message="",
        )
        command = SimpleNamespace(post=AsyncMock(return_value=response))
        asf = SimpleNamespace(Api=SimpleNamespace(Command=command))
        opened = mock_open()

        with (
            patch(
                "activate_packages.fetch_package_list",
                return_value=["123"],
            ),
            patch(
                "activate_packages.load_activated_packages",
                return_value=[],
            ) as load_activated,
            patch(
                "activate_packages.asyncio.sleep",
                new_callable=AsyncMock,
            ) as sleep,
            patch("activate_packages.random.shuffle", side_effect=lambda _: None),
            patch(
                "activate_packages.tqdm",
                side_effect=lambda iterable, desc: iterable,
            ),
            patch("builtins.open", opened),
        ):
            activated = await activate_packages.activate_packages(
                asf,
                1,
                self.config,
            )

        self.assertTrue(activated)
        load_activated.assert_called_once_with("")
        command.post.assert_awaited_once_with(
            body={"Command": "!addlicense ASF app/123"}
        )
        self.assertEqual(sleep.await_args_list, [call(74), call(0)])
        opened().write.assert_called_once_with("123,")

    async def test_main_passes_config_and_password_explicitly(self) -> None:
        asf = SimpleNamespace()
        ipc = MagicMock()
        ipc.__aenter__ = AsyncMock(return_value=asf)
        ipc.__aexit__ = AsyncMock(return_value=None)

        with (
            patch("activate_packages.IPC", return_value=ipc) as ipc_class,
            patch(
                "activate_packages.activate_packages",
                new_callable=AsyncMock,
                return_value=True,
            ) as activate,
        ):
            await activate_packages.main(self.config, "test-password")

        ipc_class.assert_called_once_with(
            ipc="http://localhost:1242",
            password="test-password",
        )
        activate.assert_awaited_once_with(asf, 1, self.config)


if __name__ == "__main__":
    unittest.main()
