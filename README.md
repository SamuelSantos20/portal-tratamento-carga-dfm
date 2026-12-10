# DFM Central de Dados

Portal local para preparar planilhas antes de uma carga manual autorizada no PostgreSQL. A edição local não se conecta ao PostgreSQL e não altera a base de destino.

- **Bases 01 a 05:** identificação pelo cabeçalho, separação dos pares de UG, tratamento conforme a origem e exportação CSV no leiaute de cada tabela. Provisões preserva PI quando presente; Saldo de Material preserva saldos vazios como NULL.
- **Base 06, SIORG:** conferência e download do original. O relatório bruto não gera CSV de carga; os dois destinos têm leiautes distintos e exigem dados que não se devem inferir.
- **Validação:** valores monetários inválidos e referências mensais inválidas bloqueiam a exportação. A carga no banco local exige confirmação e substitui os registros da tabela selecionada.

## Executar e testar localmente

Crie um ambiente virtual Python e instale as dependências do repositório com `python -m pip install -r requirements.txt`. Depois:

```sh
cd frontend
npm ci
npm run build
cd ..
python -m uvicorn preview:app --host 127.0.0.1 --port 8082
```

Abra `http://127.0.0.1:8082`. Para executar as regressões sem acesso ao banco ou a dados reais, use `python validar_tratamentos.py`. Consulte [as instruções da edição Windows](desktop/LEIA-ME.txt) para detalhes do executável e da importação no pgAdmin.

Os CSVs para carga usam UTF-8 sem BOM, delimitador ponto e vírgula e a ordem de colunas exibida na prévia. Não inclua identificadores automáticos ou colunas geradas no comando de importação.
