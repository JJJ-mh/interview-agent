"""
ScraperRegistry — 自动发现 + 注册所有爬虫。

新加爬虫只需在 questions/ 或 jobs/ 目录下新建一个文件，
继承 BaseScraper 并放到 __init__.py 的导出列表里，
registry 自动发现，无需改任何已有代码。

用法:
    registry = ScraperRegistry()
    registry.discover()                # 自动发现
    report = registry.run_all()        # 全部执行
    report = registry.run_one("github_llm")  # 单个执行
"""

import importlib
import pkgutil
import logging
from pathlib import Path
from typing import Optional

from src.data.scraper.base import BaseScraper
from src.data.scraper.models import ScrapeReport, ScrapeResult

logger = logging.getLogger(__name__)


class ScraperRegistry:
    """爬虫注册表"""

    def __init__(self):
        self._scrapers: dict[str, BaseScraper] = {}

    # ── 注册 ──

    def register(self, scraper: BaseScraper) -> None:
        """手动注册一个爬虫"""
        if scraper.name in self._scrapers:
            logger.warning(f"覆盖已注册的爬虫: {scraper.name}")
        self._scrapers[scraper.name] = scraper

    def discover(self, package_path: str = None) -> int:
        """自动发现 scrapers 包下的所有爬虫子类。

        扫描 src/data/scraper/{questions,jobs}/ 下所有 .py 文件，
        导入每个模块，找到 BaseScraper 的子类并注册。

        新加爬虫的流程:
          1. 在 questions/xxx.py 写新类（继承 BaseScraper）
          2. 在 questions/__init__.py 里 import 它
          3. discover() 自动发现注册

        不需要改 registry.py。

        Returns:
            发现的爬虫数量
        """
        import src.data.scraper.questions as q_pkg
        import src.data.scraper.jobs as j_pkg

        count = 0
        for pkg in [q_pkg, j_pkg]:
            pkg_path = Path(pkg.__path__[0])
            for module_info in pkgutil.iter_modules([str(pkg_path)]):
                module_name = f"{pkg.__name__}.{module_info.name}"
                try:
                    importlib.import_module(module_name)
                except ImportError as e:
                    logger.warning(f"跳过模块 {module_name}: {e}")
                    continue

        # 找到所有 BaseScraper 的子类
        for subclass in BaseScraper.__subclasses__():
            try:
                instance = subclass()
                self.register(instance)
                count += 1
                logger.info(f"发现爬虫: {instance.name}")
            except Exception as e:
                logger.warning(f"无法初始化 {subclass.__name__}: {e}")

        return count

    # ── 执行 ──

    def run_all(self) -> ScrapeReport:
        """执行所有已注册的爬虫。"""
        report = ScrapeReport()
        for name in self._scrapers:
            result = self._run_scraper(name)
            if result:
                report.results.append(result)
        report.mark_finished()
        logger.info(report.summary())
        return report

    def run_one(self, name: str) -> Optional[ScrapeResult]:
        """执行单个爬虫"""
        if name not in self._scrapers:
            logger.error(f"爬虫 '{name}' 未注册。可用: {list(self._scrapers.keys())}")
            return None
        return self._run_scraper(name)

    def _run_scraper(self, name: str) -> ScrapeResult:
        logger.info(f"{'='*40}")
        logger.info(f"Running: {name}")
        logger.info(f"{'='*40}")
        return self._scrapers[name].run()

    # ── 查询 ──

    def list(self) -> list[dict]:
        """列出所有注册的爬虫信息"""
        return [
            {
                "name": s.name,
                "description": s.description,
                "item_type": s.item_type.value,
                "source": s.source.value,
            }
            for s in self._scrapers.values()
        ]

    def get(self, name: str) -> Optional[BaseScraper]:
        return self._scrapers.get(name)

    def __len__(self):
        return len(self._scrapers)
