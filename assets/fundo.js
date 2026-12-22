// Fundo escuro ou claro. A escolha fica guardada e vale para o mapa e para todas as páginas.
(() => {
  const raiz = document.documentElement;
  const guardado = () => { try { return localStorage.getItem('fundo'); } catch { return null; } };
  const aplica = fundo => {
    raiz.style.colorScheme = fundo === 'claro' ? 'light' : 'dark';
    document.querySelectorAll('.troca-fundo').forEach(b => { b.textContent = fundo === 'claro' ? 'Fundo escuro' : 'Fundo claro'; });
    dispatchEvent(new Event('trocafundo'));
  };
  aplica(guardado());
  addEventListener('DOMContentLoaded', () => aplica(guardado()));
  addEventListener('pageshow', e => { if (e.persisted) aplica(guardado()); });
  addEventListener('click', e => {
    if (!e.target.closest('.troca-fundo')) return;
    const novo = raiz.style.colorScheme === 'light' ? 'escuro' : 'claro';
    try { localStorage.setItem('fundo', novo); } catch { /* navegação privada: vale só nesta página */ }
    aplica(novo);
  });
})();
