<?php
declare(strict_types=1);
// Humanoid – přihlášení jedním heslem a vydání simulátoru. Heslo (otisk) je v soukrome/tajne.php,
// který vytváří workflow „Nasazení na Hetzner“ z tajné hodnoty ROBOT_HESLO. V repozitáři není.

require __DIR__ . '/soukrome/jadro.php';
robot_hlavicky();

const MAX_POKUSU = 8;        // chybných pokusů z jedné adresy
const OKNO_POKUSU = 900;     // za 15 minut

$soukrome = __DIR__ . '/soukrome';
$tajne = robot_tajne();
if ($tajne === null) {
    http_response_code(503);
    header('Content-Type: text/plain; charset=utf-8');
    exit('Heslo zatím není nastavené. Spusť nasazení z GitHubu s tajnou hodnotou ROBOT_HESLO.');
}
robot_relace();

function pokusy_soubor(string $soukrome): string { return $soukrome . '/pokusy.json'; }
function pokusy_nacti(string $soukrome): array {
    $d = @json_decode((string) @file_get_contents(pokusy_soubor($soukrome)), true);
    $d = is_array($d) ? $d : [];
    $ted = time();
    foreach ($d as $k => $casy) { $d[$k] = array_values(array_filter((array) $casy, fn($t) => $ted - (int) $t < OKNO_POKUSU)); if (!$d[$k]) unset($d[$k]); }
    return $d;
}
$klic = sha1((string) ($_SERVER['REMOTE_ADDR'] ?? '?'));
$chyba = '';
$modely = [
    '' => ['Humanoid H22', 'emil-h22.html'],
    'r23' => ['H22 · R23', 'h22-r23.html'],
    'r22' => ['H22 · R22', 'h22-r22.html'],
    'r21' => ['H22 · R21', 'h22-r21.html'],
    'emil' => ['Emil na vysavači', 'emil-eta.html'],
    'luna' => ['Luna', 'luna.html'],
];
$model = is_string($_GET['model'] ?? null) && isset($modely[$_GET['model']]) ? $_GET['model'] : '';
function adresa_modelu(string $klic): string {
    return $klic === '' ? './' : './?model=' . $klic;
}
$adresaModelu = adresa_modelu($model);

if (isset($_GET['odhlasit'])) {
    $_SESSION = [];
    session_destroy();
    header('Location: ./');
    exit;
}

if (($_SERVER['REQUEST_METHOD'] ?? 'GET') === 'POST' && empty($_SESSION['ok'])) {
    $pokusy = pokusy_nacti($soukrome);
    if (count($pokusy[$klic] ?? []) >= MAX_POKUSU) {
        $chyba = 'Příliš mnoho chybných pokusů. Zkus to znovu za čtvrt hodiny.';
    } elseif (!hash_equals((string) ($_SESSION['csrf'] ?? ''), (string) ($_POST['csrf'] ?? ''))) {
        $chyba = 'Formulář vypršel, zkus to znovu.';
    } elseif (password_verify((string) ($_POST['heslo'] ?? ''), (string) $tajne['hash'])) {
        session_regenerate_id(true);
        $_SESSION['ok'] = true;
        unset($pokusy[$klic]);
        @file_put_contents(pokusy_soubor($soukrome), json_encode($pokusy), LOCK_EX);
        header('Location: ' . $adresaModelu);
        exit;
    } else {
        usleep(700000);
        $pokusy[$klic][] = time();
        @file_put_contents(pokusy_soubor($soukrome), json_encode($pokusy), LOCK_EX);
        $chyba = 'Heslo nesouhlasí.';
    }
}

if (($_GET['data'] ?? '') === 'tisk-r16') {
    if (empty($_SESSION['ok'])) { http_response_code(403); exit; }
    require_once __DIR__ . '/soukrome/tisk.php';
    robot_tisk_r16(is_string($_GET['file'] ?? null) ? $_GET['file'] : '');
    exit;
}

if (($_GET['data'] ?? '') === 'tisk-emil') {
    if (empty($_SESSION['ok'])) { http_response_code(403); exit; }
    $nazev = $_GET['file'] ?? '';
    $dily = ['miska', 'koule', 'sablona', 'talir', 'stojan', 'pojistka-tabletu', 'prichytka-ramene', 'stereo-lista'];
    $dovolene = ['stereo-kalibrace.zip'];
    foreach ($dily as $dil) {
        $dovolene[] = $dil . '.stl';
        $dovolene[] = $dil . '.3mf';
    }
    if (!in_array($nazev, $dovolene, true)) {
        http_response_code(404); exit;
    }
    $cesta = __DIR__ . '/app/tisk/emil/' . $nazev;
    if (!is_file($cesta)) { http_response_code(404); exit; }
    $typy = ['stl' => 'model/stl', '3mf' => 'model/3mf', 'zip' => 'application/zip'];
    header('Content-Type: ' . $typy[pathinfo($nazev, PATHINFO_EXTENSION)]);
    header('Content-Disposition: attachment; filename="' . $nazev . '"');
    header('Content-Length: ' . filesize($cesta));
    header('Cache-Control: private, no-cache');
    session_write_close();
    readfile($cesta); exit;
}

if (in_array($_GET['data'] ?? '', ['r21', 'r22', 'r23'], true)) {
    // Platné soubory vybrané revize. Staré verze na hostingu zůstávají, přístup řídí seznam vydání.
    if (empty($_SESSION['ok'])) { http_response_code(403); exit; }
    session_write_close();
    $nazev = $_GET['file'] ?? '';
    $adresar = __DIR__ . '/app/' . $_GET['data'] . '/';
    $typy = ['zip' => 'application/zip', 'html' => 'text/html; charset=utf-8',
             'csv' => 'text/csv; charset=utf-8', 'md' => 'text/plain; charset=utf-8'];
    if (!is_string($nazev) || !preg_match('/^[a-zA-Z0-9_-]+[.](zip|html|csv|md)$/D', $nazev, $shoda)
        || !is_file($adresar . 'platne.txt') || !in_array($nazev, file($adresar . 'platne.txt', FILE_IGNORE_NEW_LINES), true)
        || !is_file($adresar . $nazev)) { http_response_code(404); exit; }
    // Přehrávač pohybů R23 má 16 MB a prohlížeč kloubů 10 MB: prohlížeč si soubor ponechá a při dalším otevření se jen ověří (304),
    // dokud se na serveru nezmění. Bez přihlášení vrací 403 výše, takže uložená kopie se bez relace neotevře.
    $cesta = $adresar . $nazev;
    $etag = '"' . sha1($_GET['data'] . '/' . $nazev . ':' . filemtime($cesta) . ':' . filesize($cesta)) . '"';
    header('Content-Type: ' . $typy[$shoda[1]]);
    header('Cache-Control: private, no-cache');
    header('ETag: ' . $etag);
    if (str_replace('-gzip', '', trim((string) ($_SERVER['HTTP_IF_NONE_MATCH'] ?? ''))) === $etag) { http_response_code(304); exit; }
    header('Content-Length: ' . filesize($cesta));
    if (in_array($shoda[1], ['zip', 'csv'], true)) {
        header('Content-Disposition: attachment; filename="' . $nazev . '"');
    }
    readfile($cesta);
    exit;
}

if (($_GET['data'] ?? '') === 'tisk-pevnost') {
    // zesílené nosné rámy z pevnostních etap a zkušební vzorky tisku (STL a projekty 3MF pro slicer), jen po přihlášení
    if (empty($_SESSION['ok'])) { http_response_code(403); exit; }
    $nazev = $_GET['file'] ?? '';
    if (!is_string($nazev) || !preg_match('/^(ram-[0-9]{2}(-[lp])?(-[a-z]+)?-etapa[0-9]+|vzorek-[a-z0-9]+(-[a-z0-9]+)*)\.(stl|3mf)$/', $nazev)) { http_response_code(404); exit; }
    $cesta = __DIR__ . '/app/tisk/pevnost/' . $nazev;
    if (!is_file($cesta)) { http_response_code(404); exit; }
    // jen platné rámy: nasazení nemaže, starší (opravené) STL na serveru zůstávají – seznam platných vzniká při sestavení stránky
    $platne = __DIR__ . '/app/tisk/pevnost/platne.txt';
    if (is_file($platne) && !in_array($nazev, file($platne, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES), true)) { http_response_code(404); exit; }
    header('Content-Type: ' . (str_ends_with($nazev, '.3mf') ? 'model/3mf' : 'model/stl'));
    header('Content-Disposition: attachment; filename="' . $nazev . '"');
    header('Content-Length: ' . filesize($cesta));
    header('Cache-Control: private, no-cache');
    session_write_close();
    readfile($cesta); exit;
}

if (!empty($_SESSION['ok']) && ($_GET['data'] ?? '') === 'kondo') {
    // data prohlížeče Kondo (3,7 MB) se stahují až při jeho otevření, ne s každým načtením simulátoru
    $f = __DIR__ . '/app/kondo-data.json';
    if (!is_file($f)) { http_response_code(404); exit; }
    $etag = '"' . sha1(filemtime($f) . ':' . filesize($f)) . '"';
    header('Content-Type: application/json; charset=utf-8'); header('Cache-Control: private, max-age=86400'); header('ETag: ' . $etag);
    if (str_replace('-gzip', '', trim((string) ($_SERVER['HTTP_IF_NONE_MATCH'] ?? ''))) === $etag) { http_response_code(304); exit; }
    readfile($f); exit;
}

if (!empty($_SESSION['ok'])) {
    $soubor = __DIR__ . '/app/' . $modely[$model][1];
    if (!is_file($soubor)) { http_response_code(500); exit('Soubor simulátoru na serveru chybí.'); }
    if (empty($_SESSION['csrf'])) { $_SESSION['csrf'] = bin2hex(random_bytes(16)); }
    header('Content-Type: text/html; charset=utf-8');
    header('Cache-Control: private, no-cache');
    // Simulátor má ~15 MB: prohlížeč si ho drží v mezipaměti a při dalším otevření se jen ověří (304), dokud se soubor ani relace nezmění.
    $etag = '"' . sha1($adresaModelu . ':' . filemtime(__FILE__) . ':' . filemtime($soubor) . ':' . filesize($soubor) . ':' . (string) $_SESSION['csrf']) . '"';
    header('ETag: ' . $etag);
    if (str_replace('-gzip', '', trim((string) ($_SERVER['HTTP_IF_NONE_MATCH'] ?? ''))) === $etag) { http_response_code(304); exit; }
    // Klíč pro odesílání přepočtu (api.php) – vkládá se do stránky až po přihlášení.
    $meta = '<meta name="robot-csrf" content="' . htmlspecialchars((string) $_SESSION['csrf'], ENT_QUOTES) . '"><meta name="robot-api" content="api.php">';
    $meta .= '<link rel="stylesheet" href="./modely.css">';
    $aktualni = ' aria-current="page"';
    $navigace = '<nav id="robot-modely" aria-label="Model robota">';
    foreach ($modely as $id => [$nazev]) {
        $navigace .= '<a href="' . adresa_modelu($id) . '"' . ($model === $id ? $aktualni : '') . '>' . $nazev . '</a>';
    }
    $navigace .= '</nav>';
    $html = (string) file_get_contents($soubor);
    $html = preg_replace('~</head>~i', $meta . '$0', $html, 1);
    echo preg_replace('~<body\b[^>]*>~i', '$0' . $navigace, $html, 1);
    exit;
}

if (empty($_SESSION['csrf'])) { $_SESSION['csrf'] = bin2hex(random_bytes(16)); }
header('Cache-Control: no-store');
?><!doctype html>
<html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>Přihlášení · <?= $model === 'luna' ? 'Luna' : 'Humanoid' ?></title>
<style>
:root { color-scheme: dark }
* { box-sizing: border-box }
body {
    display: grid;
    place-items: center;
    margin: 0;
    min-height: 100vh;
    min-height: 100svh;
    padding: 1.2rem;
    background: radial-gradient(ellipse at 50% 42%, #1a2c3d, #0d141e 65%);
    color: #eef5fc;
    font: 1rem/1.5 "Segoe UI", system-ui, sans-serif;
}
form {
    width: min(100%, 25rem);
    padding: clamp(1.25rem, 5vw, 2rem);
    border: 1px solid #35495e;
    border-radius: 18px;
    background: #151f2c;
    box-shadow: 0 18px 64px #050c164d;
}
h1 {
    position: relative;
    margin: 0 0 1.6rem;
    padding-top: 3.85rem;
    font-size: clamp(1.3rem, 5vw, 1.55rem);
    letter-spacing: -.035em;
    font-weight: 650;
    line-height: 1.2;
}
h1::before, h1::after { content: ""; position: absolute }
h1::before {
    left: 0;
    top: 0;
    width: 44px;
    height: 44px;
    border-radius: 13px;
    background: #55e1c4;
}
h1::after {
    box-sizing: border-box;
    left: 7px;
    top: 11px;
    width: 30px;
    height: 22px;
    border: 3px solid #102936;
    border-radius: 8px;
    background: radial-gradient(ellipse 2.4px 3.7px at 30% 50%, #102936 85%, transparent 100%),
                radial-gradient(ellipse 2.4px 3.7px at 70% 50%, #102936 85%, transparent 100%);
}
label { display: block; color: #c9d9e8; font-weight: 550; margin-bottom: .48rem }
input, button { width: 100%; padding: .72rem .9rem; font: inherit; border-radius: 9px }
input { color: #eef5fc; background: #101925; border: 1px solid #445d74 }
button { margin-top: 1.2rem; background: #55e1c4; color: #082a27; border: 0; font-weight: 650; cursor: pointer }
button:hover { background: #83eed7 }
input:focus-visible, button:focus-visible { outline: 2px solid #55e1c4; outline-offset: 3px }
p[role="alert"] { color: #ffb3a5; margin: 1rem 0 0 }
</style></head>
<body><form method="post" action="<?= $adresaModelu ?>" autocomplete="on">
<h1><?= $model === '' ? 'Humanoid' : $modely[$model][0] ?> · simulátor</h1>
<label for="heslo">Heslo</label>
<input type="password" id="heslo" name="heslo" autocomplete="current-password" required autofocus>
<input type="hidden" name="csrf" value="<?= htmlspecialchars((string) $_SESSION['csrf'], ENT_QUOTES) ?>">
<button type="submit">Přihlásit se</button>
<?php if ($chyba !== ''): ?><p role="alert"><?= htmlspecialchars($chyba, ENT_QUOTES) ?></p><?php endif; ?>
</form></body></html>
