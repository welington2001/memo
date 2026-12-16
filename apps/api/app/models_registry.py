"""Importa todos os modelos para o metadata (usado pela API, testes e Alembic)."""


def import_all():
    from app.ai_gateway import models as _ai  # noqa: F401
    from app.memory import models as _mem  # noqa: F401
    from app.recordings import models as _rec  # noqa: F401
    from app.tasks import models as _tasks  # noqa: F401
    from app.users import models as _users  # noqa: F401
