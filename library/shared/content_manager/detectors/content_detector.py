import abc
from typing import Type, Collection

from ..provider import ContentProvider
from ..providers import register_provider
from ..providers.source1_gameinfo_provider import Source1GameInfoProvider
from ....utils import TinyPath
from .....logger import SourceLogMan

logger = SourceLogMan().get_logger('ContentDetector')


class ContentDetector(abc.ABC):

    @classmethod
    @abc.abstractmethod
    def game(cls) -> str:
        raise NotImplementedError("Implement me")

    @classmethod
    @abc.abstractmethod
    def find_game_root(cls, path: TinyPath) -> TinyPath | None:
        raise NotImplementedError("Implement me")

    @classmethod
    @abc.abstractmethod
    def scan(cls, path: TinyPath) -> tuple[Collection[ContentProvider] | None, TinyPath | None]:
        raise NotImplementedError("Implement me")

    @staticmethod
    def add_provider(provider: ContentProvider, content_providers: set[ContentProvider]):
        if provider not in content_providers:
            content_providers.add(register_provider(provider))

    @classmethod
    def add_gameinfo(cls, gameinfo_path: TinyPath, content_providers: set[ContentProvider]):
        """Mount a gameinfo.txt. A broken one is skipped, so it can't hide the rest of the game."""
        try:
            provider = Source1GameInfoProvider(gameinfo_path)
        except ValueError as ex:
            logger.warn(f'Ignoring {gameinfo_path}: {ex}')
            return
        cls.add_provider(provider, content_providers)

    @classmethod
    def add_if_exists(cls, path: TinyPath,
                      content_provider_class: Type[ContentProvider],
                      content_providers: set[ContentProvider]):
        if path.exists():
            cls.add_provider(content_provider_class(path), content_providers)
