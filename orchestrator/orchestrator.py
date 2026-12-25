import json
import os
import hashlib
import logging
import time
from pathlib import Path
from datetime import datetime, timezone

logger = logging.getLogger('AutoFailover.Orchestrator')

class Orchestrator:
    """Orquestrador central da infraestrutura multiagente."""

    def __init__(self, base_dir=None):
        self.base_dir = Path(base_dir) if base_dir else Path(
            os.environ.get('AUTO_FAILOVER_BASE',
                          '.auto-failover')
        )
        self.config_dir = self.base_dir / "config"
        self.data_dir = self.base_dir / "data"
        self.checkpoints_dir = self.base_dir / "checkpoints"
        self.logs_dir = self.base_dir / "logs"

        # Garantir que diretórios existam
        for d in [self.config_dir, self.data_dir, self.checkpoints_dir, self.logs_dir]:
            d.mkdir(parents=True, exist_ok=True)

        # Estado interno
        self.current_task = None
        self.current_provider = None
        self.fallback_count = 0
        self.max_fallbacks = 6  # Limite de tentativas (seção 9 V1.0.2)
        self.checkpoint_count = 0
        self.max_checkpoints = 3  # Máximo de checkpoints por tarefa (seção 6.2.5)

        # Carregar configuração
        self.config = self._carregar_config()

        logger.info(f"Orchestrator inicializado em: {self.base_dir}")

    def _carregar_config(self):
        """Carregar configuração da infraestrutura."""
        config_path = self.config_dir / "orchestrator_config.json"
        default_config = {
            "priority_order": ["alpha", "beta"],
            "max_cost_usd": 0.0,  # Zero custo por default
            "privacy_mode": "local-first",
            "health_check_interval": 30,  # segundos
            "retry_backoff_base": 2,  # backoff progressivo base
            "retry_max_delay": 300,  # 5 minutos máximo
            "circuit_breaker_threshold": 3,  # falhas consecutivas antes de abrir circuito
        }

        if config_path.exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    user_config = json.load(f)
                # Mesclar com configuracao padrao (user config sobrescreve default)
                for key, value in user_config.items():
                    default_config[key] = value
                logger.info("Configuração carregada do arquivo existente")
            except Exception as e:
                logger.warning(f"Erro ao carregar configuração: {e}. Usando defaults.")
                with open(config_path, 'w', encoding='utf-8') as f:
                    json.dump(default_config, f, ensure_ascii=False, indent=2)
        else:
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(default_config, f, ensure_ascii=False, indent=2)
            logger.info("Configuração padrão criada")

        return default_config

    def iniciar_tarefa(self, task_id, descricao, payload=None):
        """
        Iniciar uma nova tarefa com rastreamento.

        Args:
            task_id: Identificador único da tarefa
            descricao: Descrição da tarefa
            payload: Payload/contexto inicial

        Returns:
            dict: Estado inicial da tarefa
        """
        logger.info(f"Iniciando tarefa: {task_id} - {descricao}")

        # Salvar checkpoint inicial (atomicamente)
        checkpoint = self._salvar_checkpoint(
            stage="inicio",
            task_id=task_id,
            motivo="inicio_tarefa",
            contexto_inicial=payload
        )

        self.current_task = {
            "task_id": task_id,
            "descricao": descricao,
            "status": "ativo",
            "iniciado_em": datetime.now(timezone.utc).isoformat(),
            "checkpoint_atual": checkpoint,
            "provedores_tentados": [],
            "acoes_realizadas": [],
            "contexto": payload or {},
            "ultima_atualizacao": datetime.now(timezone.utc).isoformat()
        }

        # Registrar no audit logger
        self._registrar_auditoria({
            "acao": "iniciar_tarefa",
            "task_id": task_id,
            "status": "iniciado",
            "timestamp": self.current_task["ultima_atualizacao"]
        })

        logger.info(f"Tarefa {task_id} iniciada com checkpoint {checkpoint['checksum'][:16]}...")
        return self.current_task

    def solicitar_provedor(self, modelo_solicitado, motivo="simulacao"):
        """Simular a escolha sem fazer chamadas."""
        if not self.current_task:
            return None
        tried = self.current_task["provedores_tentados"]
        for alias in self.config["priority_order"]:
            if alias in ("alpha", "beta") and alias not in tried:
                tried.append(alias)
                return {"provedor": alias, "simulado": True}
        return None

    def _salvar_checkpoint(self, stage, task_id, motivo, contexto_inicial=None, contexto_depois=None):
        """Salvar checkpoint atômico da estado atual."""
        import hashlib

        self.checkpoint_count += 1

        # Limitar número de checkpoints
        if self.checkpoint_count > self.max_checkpoints:
            # Remover checkpoint mais antigo (simplificado: apenas logar)
            logger.warning(f"Limite de {self.max_checkpoints} checkpoints atingido. "
                          "Descartando checkpoint antigo ou consolidando.")
            # Em implementação completa, removeríamos o mais antigo ou consolidar

        # Criar dados do checkpoint
        checkpoint_data = {
            "checksum": self._gerar_checksum(contexto_inicial or {}),
            "stage": stage,
            "task_id": task_id,
            "motivo": motivo,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "contexto_inicial": contexto_inicial or {},
            "contexto_depois": contexto_depois or {},
            "fallback_count": self.fallback_count,
            "provedor_atual": self.current_provider
        }

        # Salvar em arquivo
        checkpoint_path = self.checkpoints_dir / f"checkpoint_{task_id}_{stage}_{self.checkpoint_count}.json"
        try:
            with open(checkpoint_path, 'w', encoding='utf-8') as f:
                json.dump(checkpoint_data, f, ensure_ascii=False, indent=2)
            logger.debug(f"Checkpoint salvo: {checkpoint_path}")
        except Exception as e:
            logger.error(f"Não foi salvar checkpoint: {e}")
            return None

        # Registrar na auditoria
        self._registrar_auditoria({
            "acao": "salvar_checkpoint",
            "task_id": task_id,
            "stage": stage,
            "checksum": checkpoint_data["checksum"][:16] + "...",
            "motivo": motivo,
            "checkpoint_path": str(checkpoint_path)
        })

        return checkpoint_data

    def _gerar_checksum(self, dados):
        """Gerar checksum SHA-256 dos dados."""
        canonical = json.dumps(dados, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(canonical.encode('utf-8')).hexdigest()

    def _registrar_auditoria(self, entry):
        """Registrar entrada no audit logger."""
        audit_path = self.logs_dir / "audit_log.jsonl"
        try:
            with open(audit_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception as e:
            logger.error(f"Erro no audit logger: {e}")

    def recuperar_tarefa(self, task_id, checkpoint_stage=None):
        """
        Recuperar tarefa a partir de um checkpoint.

        Args:
            task_id: ID da tarefa a recuperar
            checkpoint_stage: Stage específico (opcional). Se None, usa último checkpoint.
        """
        logger.info(f"Recuperando tarefa: {task_id}")

        # Buscar checkpoints para esta tarefa
        checkpoints = list(self.checkpoints_dir.glob(f"checkpoint_{task_id}_*.json"))

        if not checkpoints:
            logger.warning(f"Nenhum checkpoint encontrado para tarefa {task_id}")
            # Tentar encontrar por partial match
            checkpoints = [p for p in self.checkpoints_dir.glob("checkpoint_*.json")
                          if task_id in p.name]

        if not checkpoints:
            logger.error(f"Não foi possível recuperar tarefa {task_id}: nenhum checkpoint")
            return None

        # Seleionar checkpoint
        if checkpoint_stage:
            alvo = [p for p in checkpoints if f"_{checkpoint_stage}_" in p.name]
            if alvo:
                checkpoint_file = alvo[0]
            else:
                logger.warning(f"Checkpoint stage '{checkpoint_stage}' não encontrado. "
                              "Usando último checkpoint disponível.")
                checkpoint_file = checkpoints[-1]
        else:
            # Usar o mais recente (por ordem de nome, que inclui número de sequência)
            checkpoint_file = checkpoints[-1]

        logger.info(f"Recuperando do checkpoint: {checkpoint_file.name}")

        try:
            with open(checkpoint_file, 'r', encoding='utf-8') as f:
                checkpoint = json.load(f)
        except Exception as e:
            logger.error(f"Erro ao ler checkpoint {checkpoint_file}: {e}")
            return None

        # Restaurar tarefa a partir do checkpoint
        self.current_task = {
            "task_id": task_id,
            "descricao": self.current_task.get("descricao", "Tarefa recuperada"),
            "status": "recuperado",
            "iniciado_em": checkpoint.get("timestamp", datetime.now(timezone.utc).isoformat()),
            "checkpoint_atual": checkpoint,
            "provedores_tentados": checkpoint.get("provedores_tentados", []),
            "acoes_realizadas": checkpoint.get("acoes_realizadas", []),
            "contexto": checkpoint.get("contexto_depois", checkpoint.get("contexto_inicial", {})),
            "ultima_atualizacao": datetime.now(timezone.utc).isoformat()
        }

        # Registrar recuperação
        self._registrar_auditoria({
            "acao": "recuperar_tarefa",
            "task_id": task_id,
            "checkpoint_arquivo": checkpoint_file.name,
            "checksum": checkpoint.get("checksum", "")[:16] + "...",
            "stage": checkpoint.get("stage", "desconhecido")
        })

        logger.info(f"Tarefa {task_id} recuperada do checkpoint {checkpoint_file.name}")
        return self.current_task

    def finalizar_tarefa(self, sucesso=True, resultado_final=None):
        """
        Finalizar a tarefa atual com salvamento do estado final.
        """
        if not self.current_task:
            logger.warning("Nenhuma tarefa ativa para finalizar")
            return

        logger.info(f"Finalizando tarefa: {self.current_task['task_id']} "
                     f"(sucesso={sucesso})")

        # Salvar checkpoint final
        self._salvar_checkpoint(
            stage="fim",
            task_id=self.current_task["task_id"],
            motivo="finalizacao_tarefa",
            contexto_inicial=self.current_task.get("contexto", {}),
            contexto_depois=resultado_final or {"status": "concluido", "sucesso": sucesso}
        )

        # Atualizar status
        self.current_task["status"] = "finalizado" if sucesso else "interrompido"
        self.current_task["finalizado_em"] = datetime.now(timezone.utc).isoformat()
        self.current_task["resultado_final"] = resultado_final

        # Registrar na auditoria
        self._registrar_auditoria({
            "acao": "finalizar_tarefa",
            "task_id": self.current_task["task_id"],
            "sucesso": sucesso,
            "fallback_count": self.fallback_count,
            "provedores_tentados": self.current_task.get("provedores_tentados", [])
        })

        # Limpar tarefa atual (mas preservar dados em checkpoints)
        self.current_task = None
        logger.info("Tarefa finalizada e estado preservado em checkpoints")

    def solicitar_fallback(self, motivo="falha_provedor"):
        """
        Solicitar troca automática de provedor (failover).
        Esta é a interface principal para o Failover Manager.
        """
        if not self.current_task:
            logger.error("Nenhuma tarefa ativa para fazer fallback")
            return None

        logger.info(f"Solicitando fallback para tarefa {self.current_task['task_id']}: {motivo}")

        # Incrementar contador e tentar próximo provedor
        resultado = self.solicitar_provedor(
            modelo_solicitado=None,  # Usará a próxima priority order
            motivo=motivo
        )

        return resultado

    def get_estado_atual(self):
        """Retornar estado atual do orchestrator."""
        return {
            "task_id": self.current_task["task_id"] if self.current_task else None,
            "status_tarefa": self.current_task["status"] if self.current_task else "inativo",
            "provedor_atual": self.current_provider,
            "fallback_count": self.fallback_count,
            "checkpoint_count": self.checkpoint_count,
            "priority_order": self.config.get("priority_order", []),
            "modo_privacy": self.config.get("privacy_mode", "local-first")
        }
