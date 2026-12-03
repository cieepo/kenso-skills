"""kenso_kit - shared toolkit for kenso engines.

Built with kenso-skills - https://github.com/cieepo/kenso-skills

Modules (import only what you need; heavy deps are optional):
    config   load config.yaml + .env
    log      file + console logging, failure artifacts
    jobs     crash-safe job queue (csv / xlsx / inbox folder) with state
    pace     human pace, active hours, daily counters
    notify   Telegram / Discord / ntfy notifications and YES/NO approvals
    browser  Playwright persistent-profile browser with selector fallbacks
    ai       cheap runtime AI (claude CLI / OpenAI / Gemini / Ollama)
    media    ffmpeg + Pillow helpers
"""

__version__ = "1.0.0"

ROOT_MARKERS = ("config.yaml", "main.py")


class HumanNeeded(Exception):
    """Raised when a human must act (login, CAPTCHA, verification). Exit code 2."""


class ConfigError(Exception):
    """Raised for invalid or missing configuration. Exit code 3."""


class StopRun(Exception):
    """Stop the batch quietly (e.g. daily quota of a website reached, minimum gap between
    posts not passed yet). The current job stays pending, no "needs you" ping, exit code 0."""


class GiveUp(Exception):
    """This job can never succeed as it is (refused prompt, missing file, bad data):
    mark it failed right away, no retries. Fix the input, then `retry-failed`."""


class SkipJob(Exception):
    """Raise inside process() to skip a job without counting it as a failure."""


EXIT_OK = 0
EXIT_FAILED = 1
EXIT_HUMAN = 2
EXIT_CONFIG = 3
