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
$emil = ($_GET['model'] ?? '') === 'emil';
$adresaModelu = $emil ? './?model=emil' : './';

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
    $soubor = __DIR__ . ($emil ? '/app/emil-eta.html' : '/app/emil-h22.html');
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
    $navigace = '<nav id="robot-modely" aria-label="Model robota">'
        . '<a href="./"' . ($emil ? '' : $aktualni) . '>Humanoid H22</a>'
        . '<a href="./?model=emil"' . ($emil ? $aktualni : '') . '>Emil na vysavači</a></nav>';
    $html = (string) file_get_contents($soubor);
    $html = preg_replace('~</head>~i', $meta . '$0', $html, 1);
    echo preg_replace('~<body\b[^>]*>~i', '$0' . $navigace, $html, 1);
    exit;
}

if (empty($_SESSION['csrf'])) { $_SESSION['csrf'] = bin2hex(random_bytes(16)); }
header('Cache-Control: no-store');
?><!doctype html>
<html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>Přihlášení · Humanoid</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#f4f1ea;color:#1f2a30;font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
form{width:min(340px,calc(100vw - 48px));background:#fffdf8;border:1px solid #d9d2c4;border-radius:14px;padding:24px}
h1{font-size:20px;margin:0 0 16px}label{display:block;font-weight:600;margin-bottom:6px}
input{width:100%;box-sizing:border-box;font:inherit;padding:10px;border:1px solid #c9c1b2;border-radius:8px}
button{margin-top:14px;width:100%;font:600 16px/1 inherit;padding:12px;border:0;border-radius:8px;background:#1f2a30;color:#fff;cursor:pointer}
p{color:#8a3a2a;margin:12px 0 0}input:focus-visible,button:focus-visible{outline:2px solid #ad653a;outline-offset:2px}</style></head>
<body><form method="post" action="<?= $adresaModelu ?>" autocomplete="on">
<h1><?= $emil ? 'Emil na vysavači' : 'Humanoid' ?> · simulátor</h1>
<label for="heslo">Heslo</label>
<input type="password" id="heslo" name="heslo" autocomplete="current-password" required autofocus>
<input type="hidden" name="csrf" value="<?= htmlspecialchars((string) $_SESSION['csrf'], ENT_QUOTES) ?>">
<button type="submit">Přihlásit se</button>
<?php if ($chyba !== ''): ?><p role="alert"><?= htmlspecialchars($chyba, ENT_QUOTES) ?></p><?php endif; ?>
</form></body></html>
