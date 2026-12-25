from checkpoint_manager.checkpoint_manager import CheckpointManager


class TaskRecovery:
    def __init__(self, base_dir, orchestrator=None):
        self.checkpoint_mgr = CheckpointManager(base_dir)
        self.orchestrator = orchestrator

    def _registrar_tarefas_status(self):
        """Step 4: Registrar status das tarefas."""
        if self.orchestrator and self.orchestrator.current_task:
            return {
                "task_id": self.orchestrator.current_task.get("task_id"),
                "status": self.orchestrator.current_task.get("status"),
                "concluidas": len(self.orchestrator.current_task.get("acoes_realizadas", [])),
                "pendentes": "calculable",  # Em implementacao real
                "descricao": self.orchestrator.current_task.get("descricao", "N/A")
            }
        return {"status": "nenhuma_tarefa_ativa"}

    def _identificar_acoes_desconhecidas(self, task_id):
        """Step 7: Identificar acoes com resultado desconhecido."""
        # Em implementacao real, isto cruzaria o registro de acoes com os resultados
        # Se nao houver registro de resultado, considera-se desconhecido
        resultado = {"acoes_desconhecidas": [], "total": 0, "precisa_reconciliar": False}

        # Verificar se ha checkpoints que indicam acoes incompletas
        if self.checkpoint_mgr:
            checkpoint = self.checkpoint_mgr.recuperar_checkpoint(task_id)
            if checkpoint:
                # Se o ultimo checkpoint tem motivo "interrompido" ou "fallback",
                # algumas acoes podem ter resultado desconhecido
                if checkpoint.get("motivo", "").lower() in ("interrompido", "fallback", "suspensao"):
                    resultado["precisa_reconciliar"] = True
                    resultado["acoes_desconhecidas"] = [
                        "acao_sem_resultado_documentado_no_checkpoint"
                    ]

        return resultado
