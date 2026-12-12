const prehravac = document.querySelector('.transport');
const karty = [...document.querySelectorAll('.navigace [role=tab]')];
const nazvyKaret = karty.map(karta => karta.getAttribute('aria-controls'));
function otevriKartu(id, zapis = false) {
    if (!nazvyKaret.includes(id)) id = 'pohyb';
    const stereo = id === 'stereoPanel';
    if (id !== 'pohyb' && !stereo) stop();
    // Kamery i model používají stejný program, čas a rychlost přehrávání.
    if (stereo) $('simPane').insertBefore(prehravac, $('stereoResult'));
    else $('pohyb').insertBefore(prehravac, document.querySelector('.auditpanel'));
    karty.forEach((tlacitko, index) => {
        const panel = $(nazvyKaret[index]);
        const vybrana = panel.id === id;
        tlacitko.tabIndex = vybrana ? 0 : -1;
        tlacitko.setAttribute('aria-selected', String(vybrana));
        panel.hidden = !vybrana;
    });
    if (zapis && location.hash !== '#' + id) {
        history.pushState(null, '', '#' + id);
    }
    if (id === 'pohyb') fit();
    if (id === 'stereoPanel') changeStereo();
    if (id === 'zatez') zobrazZatizeni();
}
karty.forEach((karta, index) => {
    karta.onclick = () => otevriKartu(nazvyKaret[index], true);
    karta.onkeydown = event => {
        let dalsi = index;
        switch (event.key) {
            case 'ArrowRight': dalsi = (index + 1) % karty.length; break;
            case 'ArrowLeft': dalsi = (index + karty.length - 1) % karty.length; break;
            case 'Home': dalsi = 0; break;
            case 'End': dalsi = karty.length - 1; break;
            default: return;
        }
        event.preventDefault();
        karty[dalsi].focus();
        otevriKartu(nazvyKaret[dalsi], true);
    };
});
function podleOdkazu() {
    const id = location.hash.slice(1);
    if (id === 'uchyceni') $('uchyceni').open = true;
    otevriKartu(id === 'uchyceni' ? 'tisk' : id);
}
window.addEventListener('hashchange', podleOdkazu);
const katalog = [...document.querySelectorAll('.katalog article')];
function bezDiakritiky(text) {
    return text.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
}
function filtrujDily() {
    const dotaz = bezDiakritiky($('hledat').value.trim());
    let pocet = 0;
    for (const polozka of katalog) {
        polozka.hidden = !bezDiakritiky(polozka.textContent).includes(dotaz);
        if (!polozka.hidden) pocet++;
    }
    $('vyberDilu').textContent = pocet ? 'Zobrazeno ' + pocet + ' z ' + katalog.length : 'Žádný odpovídající díl';
}
$('hledat').oninput = filtrujDily;
filtrujDily();
podleOdkazu();
