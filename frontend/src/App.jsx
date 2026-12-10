import React, { useEffect, useRef, useState } from 'react';
import { ChevronRight, Clock3, Database, FileSpreadsheet, FolderOpen, Grid2X2, House, Info, Menu, Search } from 'lucide-react';
import Secao10MotorView from './components/Secao10MotorView';
import ControleGovernancaView from './components/ControleGovernancaView';
import { OverviewView, TreatedFilesView } from './components/ModulesView';

const views = {
  inicio: {
    title: 'Início', label: 'Início', code: 'INI', icon: House,
    hint: 'Acompanhe as bases locais e acesse as operações do portal.',
  },
  carga: {
    title: 'Importar planilha', label: 'Importação', code: 'IMP', icon: FileSpreadsheet,
    hint: 'Envie o arquivo e confira o tratamento antes de gravar os dados neste computador.',
  },
  banco: {
    title: 'Consulta de dados', label: 'Consulta de dados', code: 'CON', icon: Database,
    hint: 'Consulte o banco local por ano ou por termo de busca.',
  },
  arquivos: {
    title: 'Arquivos tratados', label: 'Arquivos tratados', code: 'ARQ', icon: FolderOpen,
    hint: 'Localize e baixe os CSVs já gerados neste computador.',
  },
  historico: {
    title: 'Controle de cargas', label: 'Controle de cargas', code: 'CAR', icon: Clock3,
    hint: 'Confira o arquivo, a data e o protocolo da última carga de cada base.',
  },
};

const groups = [
  {name: 'Visão geral', items: ['inicio']},
  {name: 'Processamento', items: ['carga', 'arquivos']},
  {name: 'Consultas e acompanhamento', items: ['banco', 'historico']},
];

const normalized = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();

export default function App() {
  const [view, setView] = useState('inicio');
  const [status, setStatus] = useState(null);
  const [offline, setOffline] = useState(false);
  const [menuOpen, setMenuOpen] = useState(true);
  const [query, setQuery] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchMessage, setSearchMessage] = useState('');
  const titleRef = useRef(null);
  const pendingFocus = useRef(false);
  const inputRef = useRef(null);
  const term = normalized(query);
  const matches = term ? Object.entries(views).filter(([, item]) =>
    normalized(`${item.label} ${item.title} ${item.code}`).includes(term)
  ) : [];

  async function refresh() {
    try {
      const res = await fetch('/api/status');
      if (!res.ok) throw new Error();
      setStatus(await res.json());
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }
  useEffect(() => { refresh(); }, []);
  useEffect(() => {
    if (pendingFocus.current) {
      pendingFocus.current = false;
      titleRef.current?.focus();
    }
  }, [view]);
  const count = status && Object.values(status.table_counts || {}).reduce((sum, n) => sum + Number(n || 0), 0);
  const entry = views[view];
  const nav = next => {
    if (!Object.hasOwn(views, next)) return;
    setSearchOpen(false);
    setSearchMessage('');
    setQuery('');
    if (next === view) titleRef.current?.focus();
    else {
      pendingFocus.current = true;
      setView(next);
    }
    if (next !== 'carga') refresh();
  };

  function submitSearch(e) {
    e.preventDefault();
    const exact = matches.find(([, item]) => [item.code, item.label, item.title].some(value => normalized(value) === term));
    if (exact || matches.length === 1) {
      nav((exact || matches[0])[0]);
      return;
    }
    setSearchOpen(true);
    setSearchMessage(!term ? 'Digite um nome ou código.' : !matches.length ? 'Nenhuma operação encontrada.' : 'Escolha uma operação abaixo.');
  }

  return <div className="shell dfm-shell">
    <a className="skip" href="#conteudo">Ir para o conteúdo</a>
    <header className="command-bar">
      <div className="command-brand">
        <button type="button" className="toggle-menu" aria-label="Menu Geral" aria-expanded={menuOpen} aria-controls="menu-geral" onClick={() => setMenuOpen(open => !open)}>
          <Menu size={19} aria-hidden="true"/>
        </button>
        <div className="brand">
          <span className="brand-icon" aria-hidden="true"><Grid2X2 size={19}/></span>
          <div><strong>DFM</strong><span>Central de Dados</span></div>
        </div>
      </div>
      <form className="command-search" role="search" aria-label="Buscar operação" onSubmit={submitSearch}
        onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget)) setSearchOpen(false); }}
        onKeyDown={e => { if (e.key === 'Escape' && searchOpen) { e.preventDefault(); setSearchOpen(false); inputRef.current?.focus(); } }}>
        <label className="visually-hidden" htmlFor="busca-operacao">Buscar operação</label>
        <div className="command-field">
          <input ref={inputRef} id="busca-operacao" type="search" value={query} autoComplete="off" placeholder="Nome ou código (ex.: IMP)"
            onFocus={() => { if (term) setSearchOpen(true); }}
            onChange={e => { setQuery(e.target.value); setSearchOpen(Boolean(normalized(e.target.value))); setSearchMessage(''); }}/>
          <button type="submit" aria-label="Pesquisar operação"><Search size={18} aria-hidden="true"/></button>
        </div>
        {searchOpen && <div className="command-results">
          {searchMessage && <p role="status">{searchMessage}</p>}
          {matches.length > 0 && <ul aria-label="Operações encontradas">{matches.map(([id, item]) => <li key={id}>
            <button type="button" onClick={() => nav(id)}><span className="operation-code">{item.code}</span>{item.label}</button>
          </li>)}</ul>}
          {term && !matches.length && !searchMessage && <p role="status">Nenhuma operação encontrada.</p>}
        </div>}
      </form>
      <div className={`environment ${offline ? 'unavailable' : ''}`} role="status">
        <span className="environment-dot" aria-hidden="true"/>
        {offline ? 'Banco indisponível' : status ? 'Banco local' : 'Conectando…'}
      </div>
    </header>
    <div className={`workbench ${!menuOpen ? 'menu-closed' : ''}`}>
      <aside className="side" id="menu-geral" hidden={!menuOpen}>
        <p className="side-label">Menu Geral</p>
        <nav className="nav" aria-label="Menu geral de operações">
          {groups.map(group => <div className="nav-group" key={group.name} role="group" aria-label={group.name}>
            <p className="nav-group-name">{group.name}</p>
            {group.items.map(id => {
              const item = views[id];
              return <button type="button" key={id} aria-current={view === id ? 'page' : undefined} onClick={() => nav(id)}>
                <item.icon size={16} aria-hidden="true"/><span>{item.label}</span>
              </button>;
            })}
          </div>)}
        </nav>
        <div className="side-meta"><strong>Ambiente local</strong><span>Exportação manual para PostgreSQL</span></div>
      </aside>
      <main className="main" id="conteudo" tabIndex={-1}>
        <div className="content-width">
          <div className="module-path" aria-label="Localização no portal">
            <span>Menu Geral</span><ChevronRight size={13} aria-hidden="true"/><span>{entry.label}</span>
          </div>
          <header className="page-heading">
            <div><h1 ref={titleRef} tabIndex={-1}>{entry.title}</h1><p className="page-intro">{entry.hint}</p></div>
            <span className="operation-code current-code" aria-label={`Código da operação: ${entry.code}`}>{entry.code}</span>
          </header>
          {offline && <div className="notice warning" role="status"><Info size={18} aria-hidden="true"/><span>Não foi possível consultar o banco local. Reinicie o aplicativo se o aviso persistir.</span></div>}
          <div hidden={view !== 'carga'}>
            <Secao10MotorView statusData={status} onDatabaseUpdated={refresh} onOpenDatabaseTab={() => nav('banco')} onOpenHistory={() => nav('historico')}/>
          </div>
          {view === 'inicio' && <OverviewView statusData={status} onNavigate={nav}/>}
          {view === 'arquivos' && <TreatedFilesView/>}
          {(view === 'banco' || view === 'historico') && <ControleGovernancaView key={view} statusData={status} mode={view}/>}
          <footer className="content-foot">
            <span>DFM · Central de Dados</span>
            {!offline && count != null && <span>{count.toLocaleString('pt-BR')} {count === 1 ? 'registro na base local' : 'registros na base local'}</span>}
          </footer>
        </div>
      </main>
    </div>
  </div>;
}
