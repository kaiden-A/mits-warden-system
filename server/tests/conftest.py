import pytest

from app.database import get_engine


@pytest.fixture(autouse=True)
async def dispose_database_engine():
    """Keep asyncpg connections on the event loop that created them.

    pytest-asyncio gives each async test its own loop; a pooled connection
    from the previous test cannot be reused on the new loop.
    """
    yield
    await get_engine().dispose()
