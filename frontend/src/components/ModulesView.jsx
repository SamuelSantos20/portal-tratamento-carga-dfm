import React, { useEffect, useState } from 'react';
import { ArrowRight, Database, Download, FileSpreadsheet, FolderOpen, RefreshCw, Upload } from 'lucide-react';
import { formatNumber } from '../utils/formatters';
import './ModulesView.css';

const BASES = [
  ['01','tb_provisoes','Provisões recebidas'],
  ['02','tb_saldo_material_mb','Saldos de material'],
  ['03','tb_custos_atividade','Custos por atividade'],
  ['04','tb_custos_ugr_na_liq','Custos liquidados por UG'],
  ['05','tb_custos_atividade_mes','Custos mensais por atividade'],
];
const FORMAT = new Intl.DateTimeFormat('pt-BR',{dateStyle:'short', timeStyle:'short'});
function date(value) {
  if (!value) return '—';
  const d = new Date(value.replace(' ','T'));
  return Number.isNaN(d.getTime()) ? '—' : FORMAT.format(d);
}

export function OverviewView({statusData,onNavigate}) {
  const counts = statusData?.table_counts;
  const loads = statusData?.controle_atualizacao || [];
  return <div className="dfm-modules">
    <section className="dfm-action-panel panel" aria-label="Acesso rápido">
      <div className="dfm-action-copy"><h2>Área de operações</h2><p className="sub">Envie um arquivo, confira a base identificada e decida se quer gravar a carga no banco local.</p></div>
      <div className="actions"><button type="button" className="btn primary" onClick={()=>onNavigate('carga')}><Upload size={17} aria-hidden="true"/>Importar planilha</button>
      <button type="button" className="btn secondary" onClick={()=>onNavigate('arquivos')}><FolderOpen size={17} aria-hidden="true"/>Abrir arquivos tratados</button></div>
    </section>
    <section className="panel">
      <div className="table-heading"><div><h2>Posição das bases</h2><p className="sub">Registros existentes e última carga registrada neste computador.</p></div>
      <button className="text-button" type="button" onClick={()=>onNavigate('historico')}>Controle de cargas <ArrowRight size={16} aria-hidden="true"/></button></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Posição das cinco bases">
        <table><thead><tr><th scope="col">Base</th><th scope="col">Tabela</th><th scope="col" className="dfm-num">Registros</th><th scope="col">Última carga</th><th scope="col">Situação</th></tr></thead>
        <tbody>{BASES.map(([code,id,label])=>{
          const run=loads.find(r=>r.nome_tabela===`dfm.${id}` || r.nome_tabela===id);
          return <tr key={id}><td className="dfm-code">{code}</td><th scope="row">{label}</th><td className="dfm-num">{counts ? formatNumber(counts[id] || 0) : '—'}</td><td>{date(run?.data_hora_fim || run?.data_hora_inicio)}</td><td><span className="dfm-state" data-status={run?.status==='SUCESSO'?'ok':run?.status==='ERRO'?'error':'idle'}>{!statusData ? 'Aguardando consulta' : run?.status==='SUCESSO'?'Carga concluída':run?.status==='ERRO'?'Falha na carga':run?.status==='EM_ANDAMENTO'?'Em andamento':'Sem carga registrada'}</span></td></tr>;
        })}</tbody></table>
      </div>
    </section>
  </div>;
}

const PAGE_SIZE=20;
export function TreatedFilesView() {
  const [query,setQuery]=useState('');
  const [filter,setFilter]=useState({text:'',table:''});
  const [table,setTable]=useState('');
  const [page,setPage]=useState(0);
  const [refresh,setRefresh]=useState(0);
  const [payload,setPayload]=useState(null);
  const [error,setError]=useState('');
  useEffect(()=>{
    const ac=new AbortController();
    const params=new URLSearchParams({limit:String(PAGE_SIZE),offset:String(page*PAGE_SIZE)});
    if(filter.text)params.set('busca',filter.text);
    if(filter.table)params.set('tabela',filter.table);
    setPayload(null);setError('');
    fetch('/api/secao10/exports?'+params.toString(),{signal:ac.signal}).then(r=>{
      if(!r.ok)throw new Error();
      return r.json();
    }).then(d=>{if(!ac.signal.aborted)setPayload(d);}).catch(e=>{
      if(e.name!=='AbortError')setError('Não foi possível consultar os arquivos tratados. Tente atualizar.');
    });
    return ()=>ac.abort();
  },[filter,page,refresh]);
  function search(e) {e.preventDefault();setPage(0);setFilter({text:query.trim(),table});}
  function clear() {setQuery('');setTable('');setPage(0);setFilter({text:'',table:''});}
  return <section className="panel dfm-modules">
    <div className="table-heading"><div><h2>Central de arquivos</h2><p className="sub">Baixe os CSVs gerados a partir das importações válidas nesta edição.</p></div>
      <button type="button" className="btn secondary" onClick={()=>setRefresh(v=>v+1)}><RefreshCw size={16} aria-hidden="true"/>Atualizar lista</button></div>
    <form className="dfm-filters" onSubmit={search} aria-label="Filtros dos arquivos tratados">
      <label>Arquivo ou protocolo<input type="search" maxLength={200} value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ex.: custos mensais"/></label>
      <label>Base<select value={table} onChange={e=>setTable(e.target.value)}><option value="">Todas as bases</option>{BASES.map(([code,id,name])=><option key={id} value={id}>{code} · {name}</option>)}</select></label>
      <button type="submit" className="btn primary">Buscar</button><button type="button" className="btn secondary" onClick={clear}>Limpar</button>
    </form>
    {error && <p className="notice danger" role="alert">{error}</p>}
    {!payload && !error && <p className="sub" role="status">Consultando arquivos…</p>}
    {payload?.total===0 && <div className="dfm-empty"><FileSpreadsheet size={26} aria-hidden="true"/><div><strong>{filter.text || filter.table ? 'Nenhum arquivo corresponde à busca.' : 'Ainda não há arquivos tratados.'}</strong><p className="sub">{filter.text || filter.table ? 'Ajuste ou limpe os filtros e tente de novo.' : 'Os CSVs aparecem aqui após o tratamento de uma planilha válida, mesmo antes da carga.'}</p></div></div>}
    {payload?.items?.length > 0 && <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Resultados de arquivos tratados">
        <table><thead><tr><th scope="col">Arquivo de origem</th><th scope="col">Base</th><th scope="col">Tratado em</th><th scope="col" className="dfm-num">Linhas</th><th scope="col">Carga local</th><th scope="col">CSV tratado</th></tr></thead>
        <tbody>{payload.items.map(row=><tr key={row.lote_id}><th scope="row" className="dfm-filename">{row.arquivo_origem}</th><td>{row.base} · {row.nome_base}</td><td>{date(row.tratado_em)}</td><td className="dfm-num">{formatNumber(row.linhas)}</td>
          <td><span className="dfm-state" data-status={row.carregado_em?'ok':'idle'}>{row.protocolo || (row.carregado_em?'Carregado':'Não carregado')}</span></td>
          <td>{row.disponivel ? <a className="text-button" href={`/api/secao10/download/${encodeURIComponent(row.arquivo_saida)}`} aria-label={`Baixar CSV de ${row.arquivo_origem}`}><Download size={16} aria-hidden="true"/>Baixar</a> : 'Indisponível'}</td></tr>)}</tbody></table>
      </div>
      <div className="dfm-pager"><p role="status">{page*PAGE_SIZE+1}–{page*PAGE_SIZE+payload.items.length} de {formatNumber(payload.total)}</p><div className="actions"><button type="button" className="btn secondary" disabled={!page} onClick={()=>setPage(v=>v-1)}>Anterior</button><button type="button" className="btn secondary" disabled={(page+1)*PAGE_SIZE>=payload.total} onClick={()=>setPage(v=>v+1)}>Próxima</button></div></div>
    </>}
  </section>;
}
