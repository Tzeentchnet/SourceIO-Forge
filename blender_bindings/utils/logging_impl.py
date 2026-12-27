import sys
from logging import DEBUG, Filter, Formatter, Logger, LogRecord, StreamHandler

import bpy

from ...library.utils.singleton import SingletonMeta


def get_log_file(filename):
    return bpy.data.texts.get(filename) or bpy.data.texts.new(filename)


def _get_caller_function():
    import inspect
    previous_frame = inspect.currentframe().f_back.f_back
    (filename, line_number,
     function_name, lines, index) = inspect.getframeinfo(previous_frame)
    return function_name


class BPYLoggingManager(metaclass=SingletonMeta):
    def __init__(self):
        self.loggers: dict[str, BPYLogger] = {}
        self.logger = self.get_logger("LOGGING")
        self.logger.debug('Using BPY logger')

    def get_logger(self, name):
        if name in self.loggers:
            return self.loggers[name]
        logger = self.loggers[name] = BPYLogger(name)
        return logger

    def set_logging_level(self, level):
        [logger.set_logging_level(level) for logger in self.loggers.values()]


class BPYSafeStreamHandler(StreamHandler):

    def flush(self):
        pass


class StdoutHandler(StreamHandler):
    """Writes to whatever sys.stdout is at the time of the message."""

    @property
    def stream(self):
        return sys.stdout or sys.stderr

    @stream.setter
    def stream(self, value):
        pass


class BPYLogger:
    class Filter(Filter):
        def __init__(self):
            super().__init__()
            self.function = None

        def filter(self, record: LogRecord):
            record.function = self.function or ""
            return True

    class Logger(Logger):
        pass

    def set_logging_level(self, level):
        self._logger.setLevel(level)

    def __init__(self, name):
        self.name = name
        self._filter = self.Filter()

        self._logger = self.Logger(name)
        self._logger.addFilter(self._filter)
        self._logger.handlers.clear()
        self._logger.setLevel(DEBUG)

        formatter = Formatter('[%(levelname)s]--[%(name)s:%(function)s]: %(message)s')
        stdout_handler = StdoutHandler()
        stdout_handler.setFormatter(formatter)
        self._logger.addHandler(stdout_handler)
        self._bpy_logger = BPYSafeStreamHandler()
        self._bpy_logger.setFormatter(formatter)

    def _add_bpy_file_logger(self):
        if bpy.data.__class__.__name__ == "_RestrictData":
            return
        # Opening another .blend replaces the text blocks, and a file saved earlier may already contain this one.
        self._bpy_logger.stream = get_log_file('.' + self.name)
        if self._bpy_logger not in self._logger.handlers:
            self._logger.addHandler(self._bpy_logger)

    def print(self, *args, sep=' ', end='\n', ):
        self._add_bpy_file_logger()
        self._filter.function = _get_caller_function()
        self._logger.info(sep.join(map(str, args)))

    def debug(self, message):
        self._add_bpy_file_logger()
        self._filter.function = _get_caller_function()
        self._logger.debug(message)

    def info(self, message):
        self._add_bpy_file_logger()
        self._filter.function = _get_caller_function()
        self._logger.info(message)

    def warn(self, message):
        self._add_bpy_file_logger()
        self._filter.function = _get_caller_function()
        self._logger.warning(message)

    def error(self, message):
        self._add_bpy_file_logger()
        self._filter.function = _get_caller_function()
        self._logger.error(message)

    def exception(self, message, exception=None):
        self._add_bpy_file_logger()
        self._filter.function = _get_caller_function()
        self._logger.exception(message, exc_info=exception or sys.exc_info()[1])

