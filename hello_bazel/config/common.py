from pydantic import BaseModel


class CommonConfiguration(BaseModel):
    """Configuration used by the example application."""

    who_am_i: str = "world"
