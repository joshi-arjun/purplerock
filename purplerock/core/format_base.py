from abc import ABC, abstractmethod
from typing import Any, Dict

from purplerock.core.llm_router import LLMRouter
from purplerock.core.schemas import ProductionPlan


class VideoFormat(ABC):
    name: str

    @abstractmethod
    def build_plan(
        self,
        topic: str,
        params: Dict[str, Any],
        llm: LLMRouter,
        job_id: str,
        draft: bool = False,
    ) -> ProductionPlan:
        """Compile user parameters into a universal ProductionPlan."""
        raise NotImplementedError