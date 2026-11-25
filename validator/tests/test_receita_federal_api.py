import io
import json
import ssl
from unittest.mock import patch

import pytest

from cnpj_validator.receita_federal_api import ReceitaFederalAPI, ReceitaFederalAPIError


class _DummyResponse:
    def __init__(self, payload: dict):
        self._buf = io.BytesIO(json.dumps(payload).encode("utf-8"))

    def read(self) -> bytes:
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_fazer_requisicao_uses_strict_tls_context():
    api = ReceitaFederalAPI(max_retries=1)
    captured = {}

    def fake_urlopen(request, timeout=30, context=None):
        captured["context"] = context
        return _DummyResponse({"cnpj": "11222333000181", "razao_social": "Empresa Teste"})

    with patch("cnpj_validator.receita_federal_api.urlopen", side_effect=fake_urlopen):
        data = api._fazer_requisicao("https://brasilapi.com.br/api/cnpj/v1/11222333000181")

    assert data["cnpj"] == "11222333000181"
    ctx = captured["context"]
    assert ctx.verify_mode == ssl.CERT_REQUIRED
    assert ctx.check_hostname is True


def test_consultar_fallback_to_receitaws_parses_payload():
    api = ReceitaFederalAPI(api_preferida="brasilapi", max_retries=1)
    api._min_interval = 0.0

    receitaws_payload = {
        "status": "OK",
        "cnpj": "11.222.333/0001-81",
        "nome": "EMPRESA EXEMPLO LTDA",
        "fantasia": "EXEMPLO",
        "situacao": "ATIVA",
        "data_situacao": "01/01/2020",
        "motivo_situacao": "",
        "abertura": "01/01/2015",
        "porte": "DEMAIS",
        "natureza_juridica": "206-2 - Sociedade Empresária Limitada",
        "atividade_principal": [{"code": "62.01-5-01", "text": "Desenvolvimento de software"}],
        "atividades_secundarias": [{"code": "62.02-3-00", "text": "Consultoria"}],
        "logradouro": "RUA A",
        "numero": "100",
        "complemento": "",
        "bairro": "CENTRO",
        "municipio": "SAO CARLOS",
        "uf": "SP",
        "cep": "13560-000",
        "telefone": "(16) 3333-0000",
        "email": "contato@exemplo.com",
        "capital_social": "10000.50",
        "qsa": [{"nome": "Socio Um", "qual": "49-Sócio-Administrador"}],
        "simples": {"optante": True},
        "simei": {"optante": False},
    }

    def fake_request(url: str) -> dict:
        if "brasilapi" in url:
            raise ReceitaFederalAPIError("BrasilAPI indisponível", status_code=503)
        return receitaws_payload

    with patch.object(api, "_fazer_requisicao", side_effect=fake_request):
        res = api.consultar("11222333000181", usar_fallback=True)

    assert res.razao_social == "EMPRESA EXEMPLO LTDA"
    assert res.nome_fantasia == "EXEMPLO"
    assert res.cnae_principal == {"codigo": "62.01-5-01", "descricao": "Desenvolvimento de software"}
    assert len(res.cnaes_secundarios) == 1
    assert res.capital_social == 10000.50
    assert res.simples_nacional == {"optante": True}
    assert res.mei is False


def test_parse_receitaws_error_status_raises():
    api = ReceitaFederalAPI()
    with pytest.raises(ReceitaFederalAPIError, match="CNPJ inválido"):
        api._parse_receitaws({"status": "ERROR", "message": "CNPJ inválido"})
