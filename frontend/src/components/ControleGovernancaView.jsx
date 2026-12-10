import React, { useEffect, useState } from 'react';
import {
  Database,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Search,
  Table,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import { formatCurrency, formatNumber } from '../utils/formatters';

const TABLE_OPTIONS = [
  { id: 'tb_provisoes', prefix: '01 • dfm.tb_provisoes (Provisões Recebidas)' },
  { id: 'tb_saldo_material_mb', prefix: '02 • dfm.tb_saldo_material_mb (Saldo de Material)' },
  { id: 'tb_custos_atividade', prefix: '03 • dfm.tb_custos_atividade (Custos por Atividade)' },
  { id: 'tb_custos_ugr_na_liq', prefix: '04 • dfm.tb_custos_ugr_na_liq (Custos Liquidados por UGR)' },
  { id: 'tb_custos_atividade_mes', prefix: '05 • dfm.tb_custos_atividade_mes (Custos Mensais)' },
];

export default function ControleGovernancaView({ statusData, mode = "banco" }) {
  const [selectedTable, setSelectedTable] = useState('tb_custos_atividade');
  const [search, setSearch] = useState('');
  const [ano, setAno] = useState('TODOS');
  const [page, setPage] = useState(0);
  const [explorerData, setExplorerData] = useState(null);

  const [explorerError, setExplorerError] = useState('');
  const [loading, setLoading] = useState(false);
  const countMap = statusData?.table_counts || {};
  const limit = 50;

  useEffect(() => {
    if (mode === "historico") return;
    const controller = new AbortController();
    setExplorerData(null);
    setExplorerError('');
    setLoading(true);
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({limit:String(limit),offset:String(page * limit)});
        if (ano && ano !== 'TODOS') params.set('ano', ano);
        if (search.trim()) params.set('search',search.trim());
        const path = `/${selectedTable}?${params}`;
        const signal = controller.signal;
        const res = await fetch('/api/explorer' + path, {signal});
        const data = await res.json();
        if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Não foi possível consultar os dados.');
        if (!signal.aborted) setExplorerData(data);
      } catch (e) {
        if (!controller.signal.aborted) setExplorerError(e.message);
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }, 250);
    return () => {clearTimeout(timer); controller.abort();};
  }, [selectedTable, search, ano, page, statusData, mode]);

  return (
    <div className="space-y-6 workspace-table">
      {mode === "historico" && (
      <div className="bg-white rounded-lg border-[1.5px] border-[#E2E8F0] overflow-hidden">
        <div className="px-6 py-4 bg-[#203a55] text-white flex items-center justify-between">
          <h3 className="font-bold text-sm flex items-center gap-2">
            <Database className="w-4 h-4 text-[#d3e8fb]" />
            Última carga por tabela
          </h3>
        </div>

        {statusData?.controle_atualizacao?.length === 0 && <p className="px-6 py-4 text-slate-600">Nenhuma carga registrada neste computador.</p>}
        <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Últimas cargas">
          <table className="w-full text-sm text-left whitespace-nowrap">
            <thead className="bg-[#F8FAFC] text-slate-700 border-b border-slate-200">
              <tr>
                <th className="py-3 px-4">Tabela</th>
                <th className="py-3 px-4">Arquivo de origem</th>
                <th className="py-3 px-4">Protocolo</th>
                <th className="py-3 px-4">Data e hora</th>
                <th className="py-3 px-4 text-center">Status</th>
                <th className="py-3 px-4 text-right">Linhas gravadas</th>
                <th className="py-3 px-4 text-right">Volume Conciliado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(statusData?.controle_atualizacao || []).map((row) => (
                <tr key={row.nome_tabela} className="hover:bg-slate-50">
                  <td
                    className="py-3 px-4 font-bold text-[#1351B4]"
                    style={{ fontFamily: 'Consolas, monospace' }}
                  >
                    {row.nome_tabela}
                  </td>
                  <td className="py-3 px-4 text-slate-700">{row.arquivo_origem}</td>
                  <td
                    className="py-3 px-4 font-bold text-[#071D41]"
                    style={{ fontFamily: 'Consolas, monospace' }}
                  >
                    {row.protocolo_carga || 'Não registrado'}
                  </td>
                  <td className="py-3 px-4 text-slate-600">
                    {row.data_hora_fim || row.data_hora_inicio}
                  </td>
                  <td className="py-3 px-4 text-center">
                    <span
                      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-bold text-sm ${
                        row.status === 'SUCESSO'
                          ? 'bg-[#E8F8EC] text-[#168821]'
                          : row.status === 'EM_ANDAMENTO'
                          ? 'bg-amber-100 text-amber-800'
                          : 'bg-red-100 text-red-800'
                      }`}
                    >
                      {row.status === 'SUCESSO' && <CheckCircle2 className="w-3 h-3" />}
                      {row.status === 'EM_ANDAMENTO' && <Clock className="w-3 h-3" />}
                      {row.status === 'ERRO' && <AlertTriangle className="w-3 h-3" />}
                      {row.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right font-bold">
                    {formatNumber(row.total_linhas_carregadas)}
                  </td>
                  <td className="py-3 px-4 text-right font-bold text-[#071D41]">
                    {formatCurrency(row.soma_financeira_carregada)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      )}
      {mode === "banco" && (
      <div className="bg-white rounded-lg border-[1.5px] border-[#E2E8F0] overflow-hidden">
        <div className="p-4 bg-[#F8FAFC] border-b border-slate-200 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <h2 className="flex items-center gap-2 font-bold text-base text-[#071D41]">
            <Table className="w-4 h-4 text-[#1351B4]" />
            Registros por tabela
          </h2>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Tabela para consulta"
              value={selectedTable}
              onChange={(e) => {
                setSelectedTable(e.target.value);
                setPage(0);
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-bold text-[#071D41]"
            >
              {TABLE_OPTIONS.map((t) => {
                const cnt = countMap[t.id];
                const prefix = t.prefix;
                const label = cnt !== undefined ? `${prefix} (${formatNumber(cnt)} reg.)` : prefix;
                return (
                  <option key={t.id} value={t.id}>
                    {label}
                  </option>
                );
              })}
            </select>

            <select
              aria-label="Ano de referência"
              value={ano}
              onChange={(e) => {
                setAno(e.target.value);
                setPage(0);
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-bold"
            >
              <option value="TODOS">Todos os Anos</option>
{Array.from({length: 12}, (_, i) => new Date().getFullYear() + 2 - i).map(year => <option key={year} value={year}>{year}</option>)}
            </select>

            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
              <input
                type="text"
                aria-label="Buscar registros"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
                maxLength={100}
                placeholder="Filtrar UG, Ação, Atividade, NE..."
                className="pl-8 pr-3 py-1.5 rounded-md border border-slate-300 text-sm w-full sm:w-60"
              />
            </div>
          </div>
        </div>

        {loading && <p className="px-6 py-4 text-slate-600" role="status">Consultando…</p>}
        {explorerError && <p className="px-6 py-4 text-red-800" role="alert">{explorerError}</p>}
        {explorerData?.total === 0 && <p className="px-6 py-4 text-slate-600">Nenhum registro encontrado com estes filtros.</p>}
        <div className="overflow-x-auto max-h-96" tabIndex={0} role="region" aria-label="Registros da tabela">
          <table className="w-full text-sm text-left whitespace-nowrap">
            <thead className="bg-[#203a55] text-white sticky top-0">
              <tr>
                {(explorerData?.columns || []).map((c) => (
                  <th
                    key={c}
                    className="py-2.5 px-3 text-sm"
                    style={{ fontFamily: 'Consolas, monospace' }}
                  >
                    {c}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(explorerData?.rows || []).map((row, idx) => (
                <tr key={idx} className="hover:bg-slate-50">
                  {(explorerData?.columns || []).map((c) => (
                    <td
                      key={c}
                      className="py-2 px-3 text-sm text-slate-700"
                      style={{ fontFamily: 'Consolas, monospace' }}
                    >
                      {row[c] === null || row[c] === '' ? (
                        <span className="text-slate-600">Não informado</span>
                      ) : (
                        String(row[c])
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="px-4 py-3 bg-[#F8FAFC] border-t border-slate-200 flex items-center justify-between text-sm text-slate-600">
          <div>
            Total de registros encontrados: <strong>{explorerData ? formatNumber(explorerData.total) : '—'}</strong>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label="Página anterior"
              disabled={page === 0}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              className="p-1 rounded border border-slate-300 bg-white disabled:opacity-40"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span>Página {page + 1}</span>
            <button
              type="button"
              aria-label="Próxima página"
              disabled={(page + 1) * limit >= (explorerData?.total || 0)}
              onClick={() => setPage((p) => p + 1)}
              className="p-1 rounded border border-slate-300 bg-white disabled:opacity-40"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      )}
    </div>
  );
}
