"""I social: emote predefiniti definiti in `definitions/tables/socials*.yaml`."""

from .actions import register_socials, run_social
from .loader import Social, load_socials

__all__ = ["Social", "load_socials", "register_socials", "run_social"]
