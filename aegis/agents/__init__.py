"""The five AEGIS agents. Each proposes; named humans decide."""
from .change import ChangeAgent
from .classification import ClassificationAgent
from .inventory import InventoryAgent
from .model_card import ModelCardAgent
from .monitoring import MonitoringAgent

ALL = [InventoryAgent, ClassificationAgent, ModelCardAgent, MonitoringAgent, ChangeAgent]
