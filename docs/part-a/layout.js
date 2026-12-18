// Running matter shared between both print editions.
const fr = document.documentElement.lang === 'fr'
const date = fr ? '18 décembre 2026' : '18 December 2026'
const pages = document.querySelectorAll('article')
for (const [i, page] of pages.entries()) {
  page.insertAdjacentHTML('afterbegin', `
    <header>
      <div class="brand">
        <img src="../../app/static/mark.svg" width="24" height="24" alt="">
        Rive
      </div>
      <div class="location">Abidjan &nbsp; / &nbsp; Côte d’Ivoire</div>
      <div class="topic">${fr ? 'Partie' : 'Part'} A &nbsp; / &nbsp; ${page.dataset.section}</div>
    </header>
  `)
  page.insertAdjacentHTML('beforeend', `
    <footer>
      <span>${fr ? 'Versements et comptes chauffeurs' : 'Payments & driver accounts'}</span>
      <span>${date}</span>
      <b>0${i+1} &nbsp; / &nbsp; 0${pages.length}</b>
    </footer>
  `)
}
