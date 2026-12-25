"""Test doubles. No live pricing, account inspection or process execution."""


class CostController:
    def __init__(self, base_dir=None):
        self.allowed = {("alpha", "alpha/small")}

    def verificar_custo_provedor(self, provider, model):
        allowed = (provider, model) in self.allowed
        return {"pode_usar": allowed, "motivos": [] if allowed else ["unknown price"]}


class FinancialBlocked(Exception):
    pass


class OfflineAdapter:
    def __init__(self, base_dir=None, max_calls=2, max_per_provider=1):
        self.cost = CostController()
        self.max_calls = max_calls
        self.max_per_provider = max_per_provider
        self.approved = []

    def verificar_disponibilidade(self):
        return {"disponivel": True, "versao": "fixture"}

    def autorizar_chamada(self, provedor, modelo, dados_sinteticos=True):
        if (dados_sinteticos is not True or len(self.approved) >= self.max_calls
                or self.approved.count(provedor) >= self.max_per_provider
                or not self.cost.verificar_custo_provedor(provedor, modelo)["pode_usar"]):
            raise FinancialBlocked("simulation refused")
        self.approved.append(provedor)
        return {"autorizado": True}


class SkillsIntegration:
    def __init__(self, base_dir=None):
        self.skills = {"alpha": ("summarize",), "beta": ("format",)}

    def listar_skills_compativeis_com(self, alias_provedor):
        return list(self.skills.get(alias_provedor, ()))


class ProjectManager:
    def __init__(self, base_dir=None):
        self.permissions = {"sample": {"read"}}

    def verificar_permissao(self, id_projeto, permissao):
        return permissao in self.permissions.get(id_projeto, set())

    def get_estado_projetos(self):
        return {"total_projetos": len(self.permissions)}
