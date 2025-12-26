import json
import random
import os
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
STATE_FILE = os.path.join(DATA_DIR, "router_state.json")

@dataclass
class ArmStats:
    count: int = 0
    total_reward: float = 0.0
    avg_reward: float = 0.0

class EpsilonGreedyBandit:
    def __init__(self, epsilon: float = 0.1):
        self.epsilon = epsilon
        # Structure: {task_type: {model_id: ArmStats}}
        self.stats: Dict[str, Dict[str, ArmStats]] = {}
        self.ensure_data_dir()
        self.load_state()

    def ensure_data_dir(self):
        if not os.path.exists(DATA_DIR):
            os.makedirs(DATA_DIR)

    def load_state(self):
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, 'r') as f:
                    data = json.load(f)
                    # Reconstruct ArmStats objects
                    for task, models in data.items():
                        self.stats[task] = {}
                        for model, stats in models.items():
                            self.stats[task][model] = ArmStats(**stats)
            except Exception as e:
                print(f"Error loading MAB state: {e}")

    def save_state(self):
        try:
            # Convert ArmStats to dicts for JSON serialization
            data = {
                task: {m: asdict(s) for m, s in models.items()}
                for task, models in self.stats.items()
            }
            with open(STATE_FILE, 'w') as f:
                json.dump(data, f, indent=2)
        except Exception as e:
            print(f"Error saving MAB state: {e}")

    def get_stats(self, task_type: str, model_id: str) -> ArmStats:
        if task_type not in self.stats:
            self.stats[task_type] = {}
        if model_id not in self.stats[task_type]:
            self.stats[task_type][model_id] = ArmStats()
        return self.stats[task_type][model_id]

    def select_arms(self, task_type: str, available_models: List[str], k: int = 1) -> List[str]:
        if not available_models:
            return []
            
        # Cold Start Logic: Check total interactions for this task
        # If total interactions are low, we force A/B testing (k=2) if possible
        total_interactions = 0
        if task_type in self.stats:
            total_interactions = sum(s.count for s in self.stats[task_type].values())
            
        is_cold_start = total_interactions < 10
        
        # If cold start, force k=2 for A/B testing
        if is_cold_start and len(available_models) >= 2:
            k = 2
            
        # Ensure we don't ask for more than available
        k = min(k, len(available_models))
        
        selected = []
        
        # Epsilon-Greedy
        # If cold start, we treat it as pure exploration (random)
        if is_cold_start or random.random() < self.epsilon:
            # Explore: Random selection
            selected = random.sample(available_models, k)
        else:
            # Exploit: Select top k models by average reward
            # Get stats for all available
            model_stats = []
            for m in available_models:
                stats = self.get_stats(task_type, m)
                model_stats.append((m, stats.avg_reward))
            
            # Sort desc by reward
            model_stats.sort(key=lambda x: x[1], reverse=True)
            selected = [m for m, _ in model_stats[:k]]
            
        return selected

    def update(self, task_type: str, model_id: str, reward: float):
        stats = self.get_stats(task_type, model_id)
        stats.count += 1
        stats.total_reward += reward
        stats.avg_reward = stats.total_reward / stats.count
        self.save_state()

# Singleton instance
bandit_manager = EpsilonGreedyBandit(epsilon=0.1)
