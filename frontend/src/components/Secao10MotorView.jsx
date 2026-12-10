import React, { useEffect, useRef, useState } from 'react';
import { AlertCircle, Check, CheckCircle2, ChevronDown, Database, Download, FileSpreadsheet, FileUp, Info, LoaderCircle, ScanLine } from 'lucide-react';
import { formatCurrency, formatNumber } from '../utils/formatters';

const BASES = [
  ['01', 'tb_provisoes', 'Provisões recebidas'],
  ['02', 'tb_saldo_material_mb', 'Saldo de material e patrimônio'],
  ['03', 'tb_custos_atividade', 'Custos por atividade'],
  ['04', 'tb_custos_ugr_na_liq', 'Custos liquidados por UG responsável'],
  ['05', 'tb_custos_atividade_mes', 'Custos mensais por atividade'],
  ['06', 'siorg_original', 'SIORG (conferência do original)'],
];

async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new Error(typeof data?.detail === 'string' ? data.detail : 'Não foi possível concluir. Tente novamente.');
  return data;
}

export default function Secao10MotorView({statusData, onDatabaseUpdated, onOpenDatabaseTab, onOpenHistory}) {
  const [step, setStep] = useState(1);
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [processingName, setProcessingName] = useState('');
  const [result, setResult] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [error, setError] = useState('');
  const [accept, setAccept] = useState(false);
  const [wide, setWide] = useState(false);
  const heading = useRef(null);
  const input = useRef(null);
  const first = useRef(true);
  useEffect(() => { if (first.current) { first.current = false; return; } heading.current?.focus(); }, [step]);

  const detectedBase = BASES.find(([, id]) => id === result?.table_name);
  const resultCode = detectedBase?.[0] || result?.file_code;
  const resultName = detectedBase?.[2] || result?.table_label || result?.short_name;
  const identification = result?.structural_analysis;
  const identificationReasons = Array.isArray(identification?.reasons) ? identification.reasons : [];
  const recognitionMethod = identification?.detection_method === 'modelo_cabecalhos'
    ? 'Modelo de cabeçalhos do Colab'
    : 'Estrutura da planilha';
  const metric = result?.metrics || {};
  const issues = result?.validation_errors || [];
  const rows = Number(metric.total_linhas_tratadas || 0);
  const valid = !result?.archive_only && result?.status === 'SUCESSO' && !issues.length && rows > 0;
  const current = statusData?.table_counts?.[result?.table_name];
  const amount = (result?.reconciliation || []).reduce((v, item) => v + Number(item.soma_tratada || 0), 0);
  const diff = (result?.reconciliation || []).reduce((v, item) => v + Math.abs(Number(item.diferenca || 0)), 0);

  async function process(file) {
    if (busy) return;
    if (!file || !/\.(csv|xlsx)$/i.test(file.name)) {
      setError('Selecione um arquivo no formato CSV ou XLSX.'); return;
    }
    setBusy(true); setError(''); setAccept(false); setWide(false); setReceipt(null);
    setProcessingName(file.name);
    try {
      const body = new FormData();
      body.append('file', file);
      const data = await request('/api/secao10/process', {method:'POST',body});
      setResult(data); setStep(2);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  async function save() {
    if (busy || !accept || !valid || receipt) return;
    setBusy(true); setError('');
    try {
      const data = await request(`/api/secao10/commit/${result.table_name}`, {
        method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({batch_id:result.batch_id}),
      });
      setReceipt(data); setStep(3); onDatabaseUpdated?.();
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  function reset() { setResult(null); setReceipt(null); setError(''); setAccept(false); setStep(1); }
  const download = (file) => `/api/secao10/download/${encodeURIComponent(file)}`;
  return <section className="flow" aria-label="Fluxo de tratamento" aria-busy={busy}>
    <ol className="steps" aria-label="Etapas da carga">
      {['Importar', 'Conferir', 'Comprovante'].map((label, index) => {
        const completed = step > index + 1;
        return <li key={label} aria-current={step === index + 1 ? 'step' : undefined} data-done={completed}>
          <span className="step-num" aria-hidden="true">{completed ? <Check size={15}/> : index + 1}</span>
          <span className="step-label">{label}</span>
          {completed && <span className="visually-hidden">Concluída</span>}
        </li>;
      })}
    </ol>
    {error && <div role="alert" className="notice danger"><AlertCircle size={19} aria-hidden="true"/><span>{error}</span></div>}
    {step === 1 && <div className="start-grid">
      <section className="panel upload-panel" aria-labelledby="upload-heading">
        <div className="panel-title">
          <span className="panel-icon"><FileSpreadsheet size={22} aria-hidden="true"/></span>
          <div>
            <h2 id="upload-heading" ref={heading} tabIndex={-1}>Arquivo de origem</h2>
            <p className="sub">O destino é identificado pelo conteúdo da planilha.</p>
          </div>
        </div>
        <div className={`drop ${drag ? 'drag' : ''}`}
          onDragOver={e => { e.preventDefault(); if (!busy) setDrag(true); }}
          onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget)) setDrag(false); }}
          onDrop={e => {
            e.preventDefault();
            setDrag(false);
            if (busy) return;
            if (e.dataTransfer.files.length > 1) { setError('Envie uma planilha por vez.'); return; }
            if (e.dataTransfer.files[0]) process(e.dataTransfer.files[0]);
          }}>
          <span className="drop-icon"><FileUp size={27} aria-hidden="true"/></span>
          <div className="drop-copy">
            <p className="drop-title">{busy ? 'Analisando arquivo…' : 'Arraste uma planilha até aqui'}</p>
            {busy
              ? <p className="filename" role="status">{processingName}</p>
              : <p>Excel (.xlsx) ou CSV (.csv)</p>}
          </div>
          <input ref={input} type="file" accept=".xlsx,.csv" hidden onChange={e => { if(e.target.files[0]) process(e.target.files[0]); e.target.value=''; }}/>
          <button type="button" className="btn primary upload-btn" disabled={busy} onClick={() => input.current?.click()}>
            {busy ? <LoaderCircle size={18} className="spin" aria-hidden="true"/> : <FileUp size={18} aria-hidden="true"/>}
            {busy ? 'Processando…' : 'Selecionar planilha'}
          </button>
        </div>
        <p className="save-note"><Info size={16} aria-hidden="true"/>Nenhum registro é gravado na importação. Você decide após conferir a prévia.</p>
      </section>
      <aside className="panel catalog" aria-labelledby="bases-heading">
        <div className="panel-title">
          <span className="panel-icon"><Database size={20} aria-hidden="true"/></span>
          <div>
            <h2 id="bases-heading">Bases reconhecidas</h2>
            <p className="sub">Confira aqui os tipos aceitos.</p>
          </div>
        </div>
        <ul>{BASES.map(([code,id,name]) => <li key={id}><span className="code">{code}</span><span>{name}</span></li>)}</ul>
        <button type="button" className="text-button" onClick={onOpenDatabaseTab}>Consultar dados locais</button>
      </aside>
    </div>}
    {step === 2 && result?.archive_only && <section className="panel">
      <h2 ref={heading} tabIndex={-1}>Conferir arquivo SIORG</h2>
      <p className="sub filename">Arquivo: <strong>{result.filename}</strong></p>
      <div className="notice warning" role="status"><Info size={18}/><div>
        <strong>{result.table_label} · original preservado</strong>
        <p>{result.treatment?.error || 'O portal não grava esta base no banco. Confira a origem e o leiaute antes da carga manual.'}</p>
      </div></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Amostra do arquivo SIORG">
        <table><thead>{(result.preview_header_rows || []).map((r,i)=><tr key={i}>{r.map((h,j)=><th scope="col" key={j}>{h}</th>)}</tr>)}</thead>
        <tbody>{(result.preview_rows || []).map((r,i)=><tr key={i}>{r.map((x,j)=><td key={j}>{x}</td>)}</tr>)}</tbody></table>
      </div>
      <div className="actions end"><button className="btn secondary" onClick={reset}>Voltar à importação</button>
        <a className="btn secondary" href={download(result.download_filename)}><Download size={16}/>Baixar arquivo original</a>
      </div>
    </section>}
    {step === 2 && result && !result.archive_only && <section className="panel">
      <h2 ref={heading} tabIndex={-1}>Conferir tratamento</h2>
      <p className="sub filename">Arquivo: <strong>{result.filename}</strong></p>
      <div className="detected-base">
        <span className="detected-icon"><ScanLine size={21} aria-hidden="true"/></span>
        <div>
          <p className="detected-label">Base identificada automaticamente</p>
          <p className="detected-name"><span className="code">{resultCode}</span> {resultName}</p>
          {(identificationReasons.length > 0 || identification?.detection_method) && <details className="evidence">
            <summary>Como a base foi identificada</summary>
            <p>Método: {recognitionMethod}.</p>
            {identificationReasons.length > 0 && <ul>{identificationReasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul>}
          </details>}
        </div>
      </div>
      <div className={`notice ${!valid ? 'danger' : 'success'}`} role={!valid ? 'alert' : 'status'}>
        {valid ? <CheckCircle2 size={18} aria-hidden="true"/> : <AlertCircle size={18} aria-hidden="true"/>}
        <div>
          <strong>{!valid ? 'Carga bloqueada' : 'Validação sem erros bloqueantes'}</strong>
          <p>{!valid ? 'Corrija o arquivo e importe novamente antes de carregar.' : 'Confira o destino, os totais e a amostra antes de confirmar.'}</p>
          {issues.length > 0 && <ul className="issues">{issues.map((issue,i)=><li key={i}>{issue}</li>)}</ul>}
        </div>
      </div>
      <dl className="kpis">
        <div><dt>Linhas lidas</dt><dd>{formatNumber(metric.total_linhas_lidas || 0)}</dd><small>{formatNumber(metric.linhas_totalizacao_removidas || 0)} totalizadores removidos</small></div>
        <div><dt>Linhas tratadas</dt><dd>{formatNumber(rows)}</dd><small>{formatNumber(metric.sentinelas_substituidas || 0)} códigos de UG substituídos</small></div>
        <div><dt>Soma dos valores tratados</dt><dd>{formatCurrency(amount)}</dd><small>Diferença apurada: {formatCurrency(diff)}</small></div>
      </dl>
      <details className="details"><summary>Conciliação por coluna</summary><ul>{(result.reconciliation || []).map((r,i)=><li key={i}><strong>{String(r.rotulo || r.coluna || r.campo || 'Coluna '+(i+1)).replaceAll('_',' ')}</strong>: {formatCurrency(r.soma_original)} antes · {formatCurrency(r.soma_tratada)} depois</li>)}</ul></details>
      <div className="table-heading"><h3>Amostra das primeiras 15 linhas</h3><button type="button" className="text-button" aria-expanded={wide} onClick={()=>setWide(v=>!v)}>{wide?'Mostrar menos colunas':'Mostrar todas as colunas'}<ChevronDown size={16} aria-hidden="true"/></button></div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Amostra da planilha tratada">
        <table><thead><tr>{(result.preview_headers || []).slice(0,wide?undefined:6).map((h,i)=><th scope="col" key={i}>{h.replaceAll('_',' ')}</th>)}</tr></thead><tbody>{(result.preview_rows || []).slice(0,15).map((r,i)=><tr key={i}>{r.slice(0,wide?undefined:6).map((x,j)=><td key={j}>{x === '' || x == null ? 'Não informado' : x}</td>)}</tr>)}</tbody></table>
      </div>
      {result.export_headers?.length > 0 && <details className="details"><summary>Ordem das colunas no CSV para PostgreSQL</summary><code>{result.export_headers.join(', ')}</code></details>}
      {valid && <div className="notice warning"><AlertCircle size={19} aria-hidden="true"/><div><strong>A carga substitui todos os registros da tabela de destino.</strong><p>{current != null ? `${formatNumber(current)} registros existentes serão substituídos por ${formatNumber(rows)} linhas tratadas.` : 'A substituição afeta somente o banco local.'}</p><label className="ack"><input type="checkbox" checked={accept} onChange={e=>setAccept(e.target.checked)}/>Entendo e quero substituir os dados locais desta tabela.</label></div></div>}
      <div className="actions end"><button className="btn secondary" disabled={busy} onClick={reset}>Voltar à importação</button>
        {result.download_filename && <a className="btn secondary" href={download(result.download_filename)}><Download size={16} aria-hidden="true"/>Baixar CSV tratado</a>}
        <button className="btn primary" disabled={!accept || !valid || busy} onClick={save}>{busy?'Gravando…':'Confirmar carga local'}</button>
      </div>
    </section>}
    {step === 3 && receipt && <section className="panel">
      <h2 ref={heading} tabIndex={-1}>Comprovante de carga</h2>
      <div className="notice success"><CheckCircle2 size={20} aria-hidden="true"/><strong>Carga concluída no banco local.</strong></div>
      <dl className="kpis">
        <div><dt>Base atualizada</dt><dd>{receipt.file_code} · {receipt.short_name}</dd></div>
        <div><dt>Registros gravados</dt><dd>{formatNumber(receipt.db_update?.linhas_inseridas || 0)}</dd></div>
        <div><dt>Protocolo</dt><dd>{receipt.db_update?.protocolo || 'Não gerado'}</dd></div>
      </dl>
      <p className="sub filename">Arquivo: {receipt.filename} · {receipt.timestamp}</p>
      <div className="actions end"><button className="btn secondary" onClick={onOpenHistory}>Ver controle de cargas</button><a className="btn secondary" href={download(receipt.download_filename)}><Download size={16} aria-hidden="true"/>Baixar CSV tratado</a><button className="btn primary" onClick={reset}>Importar outra planilha</button></div>
    </section>}
  </section>;
}
