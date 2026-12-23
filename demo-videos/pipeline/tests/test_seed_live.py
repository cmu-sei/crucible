"""`demo-videos seed` against a live stack (marked `live`; scripts/test.sh skips it).

Run it from the demo-videos/ directory, with your stack config (deploy/README.md) and the
seed users' passwords in its `users.passwords_file` or `$DEMO_VIDEOS_PASSWORD_<USER>`:

    DEMO_VIDEOS_STACK_CONFIG=deploy/stack/stack.yaml \\
      uv run --project pipeline pytest pipeline/tests/test_seed_live.py -m live
"""

import os

import pytest

from demo_videos import seeding
from demo_videos.stack import load

from .conftest import REPO

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def stack():
    if not os.environ.get("DEMO_VIDEOS_STACK_CONFIG"):
        pytest.skip("needs $DEMO_VIDEOS_STACK_CONFIG (the demo-videos-stack ConfigMap) and the passwords")
    return load()


@pytest.mark.parametrize("app", seeding.available(REPO))
def test_seed_is_idempotent_and_resets(stack, app):
    logs = []
    (first,) = seeding.run(REPO, stack, [app], log=logs.append)
    assert first.ok, "\n".join(logs)
    (second,) = seeding.run(REPO, stack, [app], log=logs.append)
    assert second.ok and second.stats.changes == 0, "\n".join(logs)
    (reset,) = seeding.run(REPO, stack, [app], reset=True, log=logs.append)
    assert reset.ok and reset.stats.deleted >= 1 and reset.stats.created >= 1, "\n".join(logs)
    (after,) = seeding.run(REPO, stack, [app], log=logs.append)
    assert after.ok and after.stats.changes == 0, "\n".join(logs)
