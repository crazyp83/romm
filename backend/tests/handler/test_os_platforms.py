from unittest.mock import AsyncMock, patch

import pytest
from tests.factories import make_platform, make_rom

from config.config_manager import Config
from handler.database import db_platform_handler, db_rom_handler
from handler.filesystem.roms_handler import NON_HASHABLE_PLATFORMS
from handler.metadata import meta_igdb_handler
from handler.metadata.platform_names import resolve_platform_name
from handler.scan_handler import scan_platform
from utils.context import initialize_context
from utils.platform_aliases import resolve_builtin_platform_slug, resolve_platform_slug
from utils.platform_slugs import UniversalPlatformSlug as UPS

OS_PLATFORMS = (
    (UPS.WINNT, "Windows NT"),
    (UPS.MAC_CLASSIC, "Classic Mac OS"),
    (UPS.MACOSX, "Mac OS X"),
    (UPS.NETWARE, "Novell NetWare"),
    (UPS.LANTASTIC, "LANtastic"),
    (UPS.NETWORK_OS, "Network OS"),
    (UPS.NEXTSTEP, "NeXTSTEP"),
    (UPS.UNIX, "Unix"),
    (UPS.SOLARIS, "Solaris"),
)


def _config() -> Config:
    return Config(PLATFORMS_BINDING={}, PLATFORMS_VERSIONS={})


@pytest.mark.parametrize(("slug", "name"), OS_PLATFORMS)
def test_os_folder_resolves_as_a_builtin_platform(slug: UPS, name: str):
    assert resolve_builtin_platform_slug(slug.value) == slug.value
    assert resolve_platform_slug(slug.value, _config()) == slug.value
    assert resolve_platform_name(slug.value) == name
    assert slug in NON_HASHABLE_PLATFORMS


def test_existing_mac_and_windows_folders_keep_their_slugs():
    config = _config()
    assert resolve_platform_slug("mac", config) == UPS.MAC.value
    assert resolve_platform_slug("macintosh", config) == UPS.MAC.value
    assert resolve_platform_slug("win", config) == UPS.WIN.value
    assert resolve_platform_slug("windows", config) == UPS.WIN.value
    assert resolve_builtin_platform_slug("mac-classic") == UPS.MAC_CLASSIC.value
    assert resolve_builtin_platform_slug("macosx") == UPS.MACOSX.value


@pytest.mark.parametrize(("slug", "name"), OS_PLATFORMS)
async def test_scan_recognises_each_os_folder_as_builtin(slug: UPS, name: str):
    with patch.object(
        meta_igdb_handler,
        "get_platform_discovery",
        new_callable=AsyncMock,
        return_value={},
    ):
        async with initialize_context():
            platform = await scan_platform(slug.value, [slug.value])

    assert platform.slug == slug.value
    assert platform.fs_slug == slug.value
    assert platform.name == name
    assert platform.igdb_id is None
    assert platform.ss_id is None
    assert platform.moby_id is None


async def test_custom_os_platform_is_kept_when_the_slug_becomes_builtin():
    stored = make_platform(
        "winnt",
        name="Winnt",
        custom_name="Lab images",
        description="Kept across the upgrade",
    )
    rom = make_rom(stored, "nt4-server")

    with patch.object(
        meta_igdb_handler,
        "get_platform_discovery",
        new_callable=AsyncMock,
        return_value={},
    ):
        async with initialize_context():
            scanned = await scan_platform("winnt", ["winnt"])

    scanned.id = stored.id
    merged = db_platform_handler.add_platform(scanned)  # noqa: TID251

    matches = [
        platform
        for platform in db_platform_handler.get_platforms()
        if platform.fs_slug == "winnt"
    ]
    assert len(matches) == 1
    assert merged.id == stored.id
    assert merged.slug == UPS.WINNT.value
    assert merged.name == "Windows NT"
    assert merged.custom_name == "Lab images"
    assert merged.description == "Kept across the upgrade"

    kept_rom = db_rom_handler.get_rom(rom.id)
    assert kept_rom is not None
    assert kept_rom.platform_id == stored.id
