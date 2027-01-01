# Dış zamanlayıcı kurulumu (Cloudflare Workers)

GitHub Actions'ın kendi `*/30` zamanlaması yoğunlukta seyreltiliyor: Kasım 2026 kayıtlarına göre günde 48 yerine
yalnızca 3-4 tur çalışıyor. Bu klasördeki küçük worker, radar turunu 10 dakikada bir (her saatin 05, 15, 25, 35, 45 ve
55. dakikası, UTC) `workflow_dispatch` ile başlatır. GitHub'daki cron yedek olarak kalır; iki tetikleme çakışırsa iş akışındaki
`concurrency` ayarı turları sıraya koyar.

- Worker'ın herkese açık adresi yoktur: `workers_dev = false`, rota yok. Dışarıdan çağrılamaz.
- `GH_TOKEN` yalnızca bu depoda ve yalnızca Actions yetkisiyle çalışır, Cloudflare'de şifreli
  saklanır. Depoya, `.env`'ye ya da ekrana yazılmaz.
- **Nöbetçi:** son başarılı tur 45 dakikadan eskiyse ya da radar başlatılamıyorsa Telegram'a doğrudan yazar
  (Grafana'dan ve GitHub'dan bağımsız). Bunun için 3. adımdaki iki Telegram secret'ı da girilmelidir.
- Zamanlayıcının başlattığı turlarda veri değişmediyse panel yeniden yayımlanmaz.
- Tüm adımlar ücretsiz planda yapılır. Alan adı ya da kredi kartı gerekmez.

## 1. GitHub anahtarı (fine-grained personal access token)

1. GitHub'da sağ üstteki profil resmi → **Settings**.
2. Sol menünün en altında **Developer settings**.
3. **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
4. Formu şöyle doldur:
   - **Token name:** `tarife-radari-zamanlayici`
   - **Description:** `Cloudflare zamanlayıcısı radar.yml'i başlatır`
   - **Resource owner:** kendi hesabın (`metinakdas`)
   - **Expiration:** **Custom** → bugünden 1 yıl sonrası. Bitiş tarihini takvimine yaz; yenileme adımı aşağıda.
   - **Repository access:** **Only select repositories** → `metinakdas/otoyol-ucretleri`
   - **Permissions** → **Repository permissions** → **Actions:** **Read and write**
     (**Metadata: Read-only** kendiliğinden eklenir.) Başka hiçbir yetki verme.
5. **Generate token** → açılan özet ekranında yetkileri bir kez daha kontrol et → **Generate token**.
6. Anahtar (`github_pat_...`) yalnızca bir kez gösterilir. Kopyala ve 3. bölümdeki adıma kadar panoda tut.
   Bir dosyaya, sohbete ya da `.env`'ye yapıştırma.

## 2. Cloudflare hesabı

1. https://dash.cloudflare.com/sign-up → e-posta ve şifreyle (ya da Google ile) kaydol.
2. Gelen doğrulama e-postasındaki bağlantıya tıkla.
3. Panelde "alan adı ekle" önerisini atla; alan adı gerekmez.
4. Sol menüden **Compute (Workers)** → **Workers & Pages** açılır. Bir `workers.dev` alt alan adı seçmen istenirse
   rastgele bir ad yazman yeterli. Bu worker o adresi kullanmaz.
5. Önerilir: sağ üst → **My Profile** → **Authentication** → **Two-Factor Authentication**'ı aç.
   Google ile girdiysen Google hesabının 2 Adımlı Doğrulaması bunu karşılar.

## 3. Worker'ı yükle (kendi PowerShell pencerende)

Bu adımlar tarayıcı girişi ve gizli giriş istediği için kendi terminalinde çalıştırılmalı.

```powershell
# Depo klasöründen:
cd tetikleyici

# 1) Cloudflare'e giriş: tarayıcı açılır → "Allow" de. Terminalde "Successfully logged in" görünür.
npx wrangler@4.156.0 login

# 2) Worker'ı yükle. Çıktıda "Deployed tarife-radari-zamanlayici triggers" ve
#    "schedule: 5,15,25,35,45,55 * * * *" görünmeli. workers.dev adresi YAZMAMALI.
npx wrangler@4.156.0 deploy

# 3) GitHub anahtarını Cloudflare'e kaydet: "Enter a secret value" sorusunda anahtarı yapıştır
#    (yazdıkların ekranda görünmez) → Enter. "Success! Uploaded secret GH_TOKEN" görünür.
npx wrangler@4.156.0 secret put GH_TOKEN

# 4) Nöbetçi uyarıları için botun anahtarı ve teknik grubun sohbet kimliği (.env'deki TELEGRAM_BOT_TOKEN ve
#    TELEGRAM_TECH_CHAT_ID değerleri)
npx wrangler@4.156.0 secret put TELEGRAM_BOT_TOKEN
npx wrangler@4.156.0 secret put TELEGRAM_CHAT_ID
```

İşin bitince panoyu temizle: başka bir metin kopyala.

## 4. Doğrulama

- Bir sonraki turu (en çok 10 dakika) bekle. Ardından GitHub → **Actions** → **Tarife Radarı**. Yeni turun tetikleyicisi
  `workflow_dispatch` olmalı.
- Cloudflare paneli → **Workers & Pages** → `tarife-radari-zamanlayici` → **Logs**: "Radar turu başlatıldı."
  görünmeli. Canlı izlemek için `npx wrangler@4.156.0 tail` de kullanılabilir.
- Hata görürsen:
  - `GitHub 401` ya da `403`: anahtar yanlış, süresi dolmuş ya da Actions yetkisi eksik.
  - `GitHub 404`: anahtar bu depoya erişemiyor (Repository access'i kontrol et).
  - `GitHub 422`: iş akışında `tetik` girdisi yok. `main` dalını kontrol et.
- Grafana'da `{app="tarife-radari"} | json | olay="tur"` sorgusunda `tetik="zamanlayici"` olan satırlar görünmeli.

## Yenileme ve durdurma

- **Anahtarın süresi dolmadan:** GitHub'da aynı anahtarın sayfasında **Regenerate token** → yeni anahtarı kopyala →
  `npx wrangler@4.156.0 secret put GH_TOKEN` ile yeniden kaydet.
- **Anahtar sızdıysa:** GitHub'da anahtarı hemen **Delete** et. Etkisi bu depoda iş akışı başlatmaktan ibarettir;
  kod, veri ya da secret okuyamaz. Ardından yeni bir anahtar oluşturup kaydet.
- **Zamanlayıcıyı durdurmak:** `npx wrangler@4.156.0 delete`. Radar GitHub'ın kendi cron'uyla
  (günde birkaç tur) çalışmaya devam eder.

## Aktarıcı (vekil): KGM ve Avrasya Tüneli erişimi

11 Aralık 2026'dan beri `www.kgm.gov.tr`, `vatandas.kgm.gov.tr` ve `avrasyatuneli.com` GitHub Actions'ın
IP adreslerinden gelen bağlantıları ağ düzeyinde düşürüyor (TCP bağlantısı hiç kurulmuyor; aynı makineden UAB ve
Resmî Gazete okunuyor). `vekil/` klasöründeki ikinci worker bu sitelere giden istekleri Cloudflare üzerinden
iletir. Radar, `VEKIL_URL` ve `VEKIL_ANAHTAR` secret'ları tanımlıysa yalnızca bu sitelere giden istekleri
aktarıcıdan geçirir (`radar/fetch.py`, `VEKIL_SITELERI`); diğer kaynaklar doğrudan okunur.

- Worker'ın `workers.dev` adresi vardır, çünkü radar ona GitHub'dan ulaşır. Doğru `X-Vekil-Anahtar` olmadan
  hiçbir şey döndürmez ve yalnızca `worker.js`'teki izinli sitelere, yalnızca https ile istek iletir.
- Anahtar rastgele üretilir, Cloudflare'de ve GitHub Secrets'ta durur; depoya ya da ekrana yazılmaz.
- Worker Frankfurt'a sabitlenmiştir (`wrangler.toml`, `[placement]`). 18 Aralık 2026 denemeleri: KGM,
  Cloudflare'in yalnızca Frankfurt noktasından gelen bağlantıları kabul ediyor (ABD, Amsterdam, Milano, Tel Aviv,
  Mumbai: 522). Avrasya Tüneli hiçbir Cloudflare noktasından açılmıyor (yalnızca Türkiye IP'lerine açık
  görünüyor); aktarıcı Avrasya için `522` döndürür.
- 21 Aralık 2026'dan beri KGM'nin DNS sunucuları Cloudflare'e yanıt vermiyor (`1.1.1.1`: `EDE 22, No Reachable
  Authority`); Google DNS adı çözüyor. Bu yüzden Cloudflare'in `fetch`'i KGM için `530` alır. Aktarıcı bu durumda
  adresi Google DNS'ten öğrenip KGM'ye doğrudan bağlanır (`vekil/soket.js`). TLS worker'ın içinde kurulur ve
  sertifika KGM'nin adına göre doğrulanır. DNS düzelirse kendiliğinden yeniden `fetch` kullanılır.
- Google DNS de KGM için zaman zaman boş döner (25 Aralık 2026 - 1 Ocak 2027: doğruluk denetimi yapılamadı). Öğrenilen
  adres 10 dakika saklanır, Google'a iki kez sorulur, yanıt yine yoksa `vekil/adres.js` içindeki bilinen adres
  (`BILINEN`) kullanılır. KGM sunucularının IP'si değişirse oradaki adresleri güncelleyin.

Kurulum (depo klasöründen, PowerShell):

```powershell
cd tetikleyici\vekil
npm ci --ignore-scripts             # TLS kütüphanesi (package-lock.json'daki sürüm)
npx wrangler@4.156.0 deploy          # çıktıdaki https://tarife-radari-vekil.<alt-ad>.workers.dev adresini not et
$a = -join ((1..48) | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) })
$a | npx wrangler@4.156.0 secret put VEKIL_ANAHTAR
$a | gh secret set VEKIL_ANAHTAR -R metinakdas/otoyol-ucretleri
gh secret set VEKIL_URL -R metinakdas/otoyol-ucretleri -b "https://tarife-radari-vekil.<alt-ad>.workers.dev/"
Remove-Variable a
```

Doğrulama: Actions'ta bir turu elle başlat; panelde Kaynaklar altında KGM satırları yeşile dönmeli.
Aktarıcı da hedefe ulaşamazsa hata kaydında `aktarıcı 502: Hedefe ulaşılamadı` görünür.

Durdurmak: `npx wrangler@4.156.0 delete` (vekil klasöründe) ve iki secret'ı GitHub'dan sil. Radar bu sitelere
yeniden doğrudan bağlanmayı dener.
