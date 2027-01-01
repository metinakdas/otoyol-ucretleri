# Tarife Radarı · köprü ve otoyol geçiş ücretleri

Köprü, tünel ve otoyol geçiş ücretleri değişmeden ya da bayramlarda geçişler ücretsiz olmadan **önce**
haber verir. Amaç bilgi sahibi olmak: onay adımı yoktur, radar bulduğunu doğrudan bildirir ve panele yazar.

Tamamen ücretsiz kaynaklarla çalışır: GitHub Actions (zamanlayıcı), Git deposu (veritabanı),
GitHub Pages (panel), Telegram, WhatsApp (isteğe bağlı) ve e-posta (bildirim). Yapay zekâ ya da ücretli API kullanılmaz.

## Ne yapar

- **KGM tarife PDF'leri:** Karayolları Genel Müdürlüğü'nün tarife sayfasındaki PDF'leri izler. Yeni ya da
  değişmiş bir PDF görünce indirir; 1–6. sınıf ücretleri ve "… tarihinden itibaren geçerlidir" satırındaki
  yürürlük tarihini okur. 15 Temmuz, FSM, YSS, Osmangazi ve 1915 Çanakkale için ücretler tabloya yazılır
  (okunabildiği sürece; aşağıdaki "Bilinen sınırlar"a bakın); otoyol PDF'leri için "belge değişti" bilgisi verilir.
- **Duyuru ve haberler:** KGM duyuruları, Ulaştırma ve Altyapı Bakanlığı haber/duyuru/basın açıklamaları ve
  Altyapı Yatırımları Genel Müdürlüğü (AYGM) haberleri ve Avrasya ile Göcek tünellerinin ücret haberleri (Bing Haberler; Avrasya için AA ve
  TRT Haber RSS akışları da; aşağıdaki "Bilinen sınırlar"). Ücret değişikliği ve ücretsiz geçiş haberlerini ayıklar, hangi geçişleri
  kapsadığını ve hangilerinin **hariç** tutulduğunu (ör. yap-işlet-devret köprüleri) çıkarır. Bakanlık bayram
  kararını geçiş adı vermeden ("Ramazan Bayramı'nda ücretsiz ulaşım") duyurduğundan, böyle başlıklarda haberin metni
  de okunur; yalnızca raylı sistemlerden söz eden haberler (millî bayramlar) karar sayılmaz.
- **Resmî Gazete:** Her günün ve varsa mükerrer sayıların içindekiler sayfası okunur. Başlığında otoyol,
  köprü, tünel, geçiş ücreti, serbest geçiş ya da ücretle birlikte Karayolları Genel Müdürlüğü geçen maddeler
  bildirilir. Başlıktan ücret değişikliği ya da ücretsiz geçiş kararı anlaşılıyorsa olağan kayıt açılır (Resmî
  Gazete resmî kaynaktır, tek başına "karar" sayılır). Anlaşılmıyorsa (ör. özelleştirme kararı, yönetmelik
  değişikliği) ya da başlık bir iptal/erteleme bildiriyorsa bilgi amaçlı `[RESMÎ GAZETE]` bildirimi gider; açık
  bir kayıt kendiliğinden iptal edilmez. Acele kamulaştırma ve taşınmaz kararları ile ilan bölümü dışarıda kalır.
  Bayramda köprü ve otoyolların ücretsiz olması, geçişlerden söz etmeyen genel bir başlıkla yayımlanır ("Kamu kurum
  ve kuruluşlarının ürettikleri bazı mal ve hizmetlerden ücretsiz … faydalanacaklar"); bu başlık bayramın izleme
  penceresinde bilgi amaçlı bildirilir, yılın geri kalanında (çoğu başka hizmetler içindir) bildirilmez.
- **Otomatik doğruluk denetimi:** Haftada bir, gişeden gişeye ücret tablosundan rastgele 10 gişe çifti ve
  sınıf seçilir ve KGM'nin resmî ücret sorgulamasıyla (vatandas.kgm.gov.tr/Toll) karşılaştırılır. Farklı çıkan
  çiftler 24 saat sonra yeniden sorulur; iki denetimde üst üste farklıysa teknik gruba `[DOĞRULUK DENETİMİ]`
  uyarısı gider. Sonuç panelde Duyurular → Kaynaklar altında görünür. Resmî sorgulama yalnızca 7 KGM otoyolunu
  kapsar. Yeni tarifesi henüz yürürlükte olmayan (ya da 2 günden kısa süredir yürürlükte olan) otoyollar
  denetlenmez: KGM sorgusunun güncellenmesi beklenir. Bir denetim en fazla birkaç dakika sürer; KGM yanıt vermezse
  3 saat sonra yeniden denenir. Denetim 1 günden uzun yapılamazsa özet e-postasında yazar, 2 gün dolunca teknik
  gruba uyarı gider.
- **Gözden kaçan zamma karşı:** Gişe ücret tablosu bir tarife belgesini izleyiciden önce yeni hâliyle okursa radar
  aynı turda o belgeyi izleyiciye de okutur; site güncellenip bildirim gecikmez. Yılbaşından 3 saat sonra
  (`donem_uyari_saat`) KGM belgeleri hâlâ eski tarihliyse `[YENİ TARİFE GÖRÜLMEDİ]` uyarısı gider. Panelde
  (Kaynaklar) ve özet e-postasında tarife dosyalarının en son ne zaman açıldığı yazar.
- **Bayram ve yılbaşı takvimi:** Bilinen dönemlerden 14–21 gün önce "izleme başladı" kaydı açar; karar
  gelince aynı kayıt karara dönüşür.
- **Hatırlatmalar:** Karar çıktığında, yürürlükten 7 ve 1 gün önce, yürürlük günü ve ücretsiz geçiş
  bittiğinde bildirim gönderir.
- **Ücret hesabı:** Giriş ve çıkış gişesi ile araç sınıfı seçilir; KGM tarifesindeki ücret ve mesafe bir
  "geçiş fişi" olarak gösterilir, güzergâh haritada çizilir. Gişe haritadan da seçilebilir; hesap adres
  çubuğunda tutulduğu için bağlantıyla paylaşılabilir. Veri: KGM tarife PDF'lerindeki gişe-gişe tablolar
  (`data/ucret-tablosu.json`; 17 otoyol tablosu, yöne göre değişen tarifeler dahil). Giriş ve çıkış farklı
  tarifelerdeyse (ör. İzmit Kuzey → Paşaköy: KMO + YSS) hesap, `config/giseler.yaml` içindeki doğrulanmış
  `baglantilar` üzerinden yapılır; aradaki serbest geçiş ücretleri eklenir ve kalemler tek tek gösterilir.
  İki farklı yol varsa "Doğrudan" ve "En ucuz" seçenek olarak sunulur (ödenen ücret gidilen yola bağlıdır).
  Rota seçilen gişenin otoyolunda başlar ve biter (ör. Kuzey Çevre'nin Kurnaköy gişesinden giren Kuzey Marmara'nın
  Kurnaköy 2 gişesinden girmiş sayılmaz); "Doğrudan" ve "En ucuz" seçeneklerinin ikisi de bu kurala uyar.
  Seçilen gişe yalnızca bir bağlantının ucuysa sonuçta not düşülür; bağlantı yoluyla doğrudan bağlı iki gişe
  arasında ücretli rota yoktur. Otoyol güzergâhı kuş uçuşunun iki katından ve en az 30 km uzunsa uyarılır.
  Giriş ile çıkış arasına ara durak eklenebilir: durakta çıkılıp yeniden girilir, parçaların ücretleri toplanır.
  Ücretine köprü dahil kalemlerde (Osmangazi, Yavuz Sultan Selim, 1915 Çanakkale) köprü ücreti ayrı satırda
  gösterilir; toplam değişmez.
  Ücretsiz geçiş kararı (bayram) sürerken tutarın altında yolun hangi kısmının ne zamana kadar ücretsiz olduğu yazılır:
  KGM'nin işlettiği 7 otoyol (`config/crossings.yaml` → `otoyollar`) ve kararda adı geçen köprüler. Tutar normal
  tarifede kalır; kararda olmayan yap-işlet-devret yolları için not çıkmaz.
  Avrupa ↔ Asya yolculuğunda Boğaz'ı nereden geçeceğini kullanıcı seçer: YSS (Kuzey Çevre / Kuzey Marmara
  tablosuna dahil) ya da şehir içinden FSM, 15 Temmuz veya Avrasya Tüneli (Mahmutbey ↔ Anadolu (Çamlıca)
  bağlantısı; geçiş ücreti ayrı kalem olarak eklenir, şehir içi seçildiğinde YSS'den geçen kalem kullanılmaz).
  Seçilmediyse sınıfın geçebildiği seçenekler arasında en az tarifeli, sonra en az bağlantılı olan önerilir;
  eşitlikte giriş Kuzey Marmara / Kuzey Çevre'deyse YSS, değilse FSM. Ücret karşılaştırılmaz. Seçim paylaşım
  bağlantısına ve kayıtlı rotalara yazılır; giriş ya da çıkış değişince öneriye döner.
- **Harita:** Sayfanın merkezindedir. Köprü, tünel ve **yalnızca KGM tarifesinde bulunan** otoyol gişeleri
  gösterilir. Gişe konumları bizim tuttuğumuz `config/giseler.yaml` kaydından gelir; radar dışarıdan
  gişe verisi almaz, harita karoları yalnızca arka plandır. Serbest geçiş (SGS) noktaları ayrı katmandadır.
  Arama; Köprü-tünel / Gişe / Serbest geçiş katmanları; bölge (7 bölge), il, otoyol ve durum ("zammı yaklaşan",
  "ücretsiz geçiş") filtreleri vardır.
- **Hesaplayıcı:** Giriş/çıkış gişesi ve sınıf; tarifeler arası geçişler, serbest geçişler ve isteğe bağlı
  Avrasya Tüneli / Göcek Tüneli / Boğaz köprüleri toplama eklenir (Avrasya gündüz ücretiyle; gece ücreti notta yazar). Doğrudan / en ucuz rota,
  gidiş-dönüş ve aylık maliyet, son rotalar (yalnızca bu cihazda), paylaşım kartı (PNG). Resmî KGM ücret
  sorgulama ve ihlalli geçiş sorgulama bağlantıları panelde.
- **Ücret geçmişi:** Köprü, tünel ve otoyolların eski ve yeni ücreti tek tabloda: hangi gün değişti, yüzde kaç değişti,
  sitede ne zaman güncellendi. Otoyola dokununca giriş gişesine göre bütün çıkışların eski ve yeni ücreti açılır.
  Yeni tarife gelince radar eskisini silmeden önce tarihleriyle `data/ucret-gecmisi.json`'a alır (köprü ve tünellerinki
  `data/crossings.json`'dadır). İlk kayıt 9 Kasım 2026'dır; daha eski tarifeler yoktur.
- **Panel:** Köprü ve tünel ücretleri (sınıf seçerek; Avrasya ve Göcek tünelleri dahil), takvim (yılbaşı ücret dönemi,
  bayramlar), bayramda ücretsiz geçişler, kayıtlar; kaynakların durumu ve KGM belgeleri. Hepsi ücretsizdir,
  API anahtarı gerekmez.

## Nasıl çalışır

Radar her 10 dakikada bir kaynakları okur, KGM'nin bütün tarife dosyalarını sorar, öncekiyle karşılaştırır ve değişiklik varsa bir **kayıt** açar.
Kayıtlar şu durumlardan geçer:

| Durum | Anlamı |
| --- | --- |
| Sinyal | Tek bir haberde geçti, teyit bekleniyor. |
| Gündemde | Yaklaşan bayram/yılbaşı dönemi ya da belirsiz bir değişiklik; izleniyor. |
| Karar çıktı | Resmî kaynak (KGM, Bakanlık, işletmeci) açıkladı ya da aynı tarihi veren iki bağımsız haber var. |
| Yürürlükte | Yürürlük tarihi geldi. |
| Kapandı | 14 gün içinde teyit gelmedi. |
| İptal / ertelendi | Açıklanan karar geri çekildi. |

Karar çıkınca ücretler `data/crossings.json` dosyasına tarihli olarak eklenir (eski kayıt silinmez,
bitiş tarihi doldurulur) ve süreli ücretsiz geçişler `data/rules/` altına "ücret 0" kuralı olarak yazılır.
Taksimetre sistemi ileride bu iki dosyayı doğrudan okuyabilir.

**İlk çalıştırma** sessizdir: kaynakların o anki hâli başlangıç olarak kaydedilir, yalnızca "KURULUM"
mesajı gider. Sonraki çalışmalarda yalnızca değişiklikler bildirilir.

## Klasörler

| Yol | İçerik |
| --- | --- |
| `radar/` | Programın kendisi (Python) |
| `config/sources.yaml` | İzlenen kaynaklar |
| `config/crossings.yaml` | Geçişler, diğer adları ve KGM PDF eşleşmeleri |
| `config/calendar.yaml` | Bayram ve yılbaşı dönemleri |
| `config/giseler.yaml` | Otoyol gişelerinin konumu ve ili (bizim kaydımız; haritadaki gişeler yalnızca buradan çizilir) |
| `config/settings.yaml` | Genel ayarlar (hatırlatma günleri, özet saati vb.) |
| `panel/` | Web paneli (tek sayfa). Harita için Leaflet `panel/vendor/leaflet/` içinde gelir (BSD lisanslı) |
| `data/` | Radarın kayıtları; radar yazar, elle düzenlenmez ([ayrıntı](data/README.md)) |
| `.github/workflows/` | GitHub Actions: 10 dakikalık çalışma ve testler |
| `tests/` | Otomatik testler ve örnek PDF'ler |
| `.env.example` | Telegram ve e-posta ayarlarının şablonu |

## Hızlı başlangıç (Windows)

Komutları proje klasöründe (`otoyol`) bir terminal açıp çalıştırın.

1. **Python 3.12 kurun** (yüklü değilse):

   ```
   winget install Python.Python.3.12
   ```

   ya da python.org'dan indirip kurulumda "Add python.exe to PATH" kutusunu işaretleyin.

2. **Sanal ortam ve bağımlılıklar:**

   ```
   py -3.12 -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

   PowerShell "running scripts is disabled" derse bir kez şunu çalıştırın:
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

3. **Paneli örnek veriyle görün:**

   ```
   python -m radar panel --ornek
   ```

   Tarayıcıda `http://localhost:8000/panel/?ornek=1` açılır. Değerler örnektir. Durdurmak için `Ctrl+C`.

4. **Kaynakları deneyin:**

   ```
   python -m radar kaynak-testi
   ```

   Her kaynağın okunup okunmadığını ve PDF'lerden okunan ücretleri gösterir. 15 Temmuz ve FSM için
   2026 tarifesinde `geçerlilik: 1 Ocak 2026 00:00 · 1. sınıf 59.00, …` satırı görünmelidir.

5. **Bildirim ayarları:** `.env` dosyasını oluşturup Telegram ve e-posta bilgilerini girin
   (aşağıdaki Telegram ve E-posta bölümlerine bakın), sonra deneme mesajı gönderin:

   ```
   copy .env.example .env
   notepad .env
   python -m radar test-bildirim
   ```

6. **İlk tur:**

   ```
   python -m radar calistir
   python -m radar panel
   ```

   İlk tur başlangıç kaydını alır ve "KURULUM" mesajı gönderir. `python -m radar durum` özeti yazdırır.

Sanal ortamı etkinleştirmeden de çalıştırabilirsiniz: `.venv\Scripts\python -m radar calistir`

## Telegram kurulumu

1. Telegram'da **@BotFather**'a `/newbot` yazın, bota ad verin. Verdiği anahtar `TELEGRAM_BOT_TOKEN` olur.
2. Bildirimlerin gideceği bir grup açın ve botu gruba ekleyin. Grupta `/start@<botun_kullanıcı_adı>` yazın.
3. Tarayıcıda `https://api.telegram.org/bot<ANAHTAR>/getUpdates` adresini açın.
   `"chat":{"id":-100…` değeri `TELEGRAM_CHAT_ID` olur (grup kimlikleri eksiyle başlar).
4. Kaynak hataları için ayrı bir teknik grup isterseniz aynı yolla `TELEGRAM_TECH_CHAT_ID` alın.
   Boş bırakırsanız bu uyarılar da ana gruba gider.

Telegram Bot API ücretsizdir.

## WhatsApp kurulumu (isteğe bağlı)

Telegram'a giden ana bildirimlerin (karar, hatırlatma, yürürlük, iptal, izleme) bir kopyası WhatsApp'a da gider.
Teknik uyarılar ve e-posta özetleri gitmez. Meta'nın **WhatsApp Cloud API test numarası** kullanılır:
ücretsizdir, ödeme yöntemi istemez, en fazla **5 doğrulanmış numaraya** mesaj atar.

1. **Uygulama:** [developers.facebook.com](https://developers.facebook.com/apps) → *Create app* → kullanım
   türü olarak WhatsApp'ı seçin. Meta bir test işletme hesabı ve test numarası oluşturur.
2. **Alıcılar:** *WhatsApp → API Setup* sayfasında *To* alanına kendi numaranızı ve arkadaşlarınızınkileri
   ekleyin (en fazla 5). Her numaraya WhatsApp'tan bir kod gelir; kodu girince numara doğrulanır.
   Numaralar ülke koduyla, `+` olmadan virgülle `WHATSAPP_TO`'ya yazılır: `905551112233,905554445566`.
3. **Phone number ID:** Aynı sayfadaki *Phone number ID* değeri `WHATSAPP_PHONE_NUMBER_ID` olur
   (test numarasının kendisi değil).
4. **Kalıcı anahtar:** Sayfadaki geçici anahtar 24 saatte biter. [business.facebook.com](https://business.facebook.com)
   → *Business settings → Users → System users* → *Add* (Admin) → *Assign assets* ile uygulamayı ve WhatsApp
   hesabını verin → *Generate token*: süre *Never*, izinler `whatsapp_business_messaging` ve
   `whatsapp_business_management`. Bu anahtar `WHATSAPP_TOKEN` olur.
5. **Şablon:** WhatsApp, alıcı önce yazmadıysa yalnızca onaylı şablonla mesaj gönderir. *WhatsApp Manager →
   Message templates → Create*: kategori **Utility**, ad `otoyol_bildirim`, dil **Turkish**, gövde:

   ```
   Tarife Radarı bildirimi:
   {{1}}
   Ayrıntılar panelde.
   ```

   Örnek değer olarak `[KARAR ÇIKTI] Köprü ve otoyol ücretleri 1 Ocak'ta değişiyor` yazın. Meta, değişkenle
   başlayan ya da biten gövdeleri reddeder; bu yüzden değişkenin önünde ve arkasında sabit metin var.
   Mesajın tamamı `{{1}}` yerine tek satır olarak gelir (satırlar " · " ile birleşir, 900 karakterde kesilir).
6. `.env`'ye üç değeri yazın (şablon adı varsayılan olarak `otoyol_bildirim`). Numaraları önceden denemek için
   *API Setup → Step 1* sayfasındaki **Send message** kullanılabilir (Meta'nın örnek şablonu gider).
   Şablon onaylanınca `python -m radar test-bildirim` ile deneyin ve GitHub'a
   `python -m radar yayinla --yalnizca-ayarlar` ile gönderin.

Test numarasının adı "Test Number" görünür; arkadaşlarınız numarayı rehbere kaydederse mesajlar düzenli gelir.
Gerçek bir işletme numarasına geçildiğinde Meta şablon mesajlarını ülkeye göre ücretlendirir.

## E-posta kurulumu

- **Şirket e-postası:** BT ekibinizden SMTP sunucusu, port ve kullanıcı bilgisini alın.
- **Gmail:** Hesapta iki adımlı doğrulama açık olmalı. Google Hesabı → Güvenlik → **Uygulama şifreleri**
  bölümünden 16 haneli bir şifre oluşturun.

  ```
  SMTP_HOST=smtp.gmail.com
  SMTP_PORT=587
  SMTP_SSL=false
  SMTP_USER=adres@gmail.com
  SMTP_PASSWORD=<16 haneli uygulama şifresi>
  SMTP_FROM=adres@gmail.com
  EMAIL_TO=ekip1@sirket.com,ekip2@sirket.com
  ```

`.env` dosyası Git'e gönderilmez (`.gitignore`). Şifreleri hiçbir zaman depoya yazmayın.

## GitHub'da yayınlama (ücretsiz)

Radar herkese açık bir GitHub deposunda çalışır: GitHub Actions 10 dakikada bir çalıştırır, panel GitHub
Pages'te yayınlanır. Depoda yalnızca kod ve kamuya açık ücret bilgileri durur; anahtarlar ve şifreler
GitHub Secrets'ta şifreli saklanır.

Yayını tek komut yapar: `python -m radar yayinla`. Komut sizin bilgisayarınızda, sizin GitHub girişinizle
çalışır. Anahtarlar `.env`'den okunup doğrudan GitHub Secrets'a yazılır; ekrana, depoya ya da komut
satırına hiçbir zaman yazılmaz.

1. **Git ve GitHub CLI'ı kurun** (bir kez), sonra yeni bir terminal açın:

   ```
   winget install --id Git.Git -e
   winget install --id GitHub.cli -e
   ```

2. **GitHub'a giriş yapın.** Tarayıcıda açılan sayfada onaylarsınız; şifre terminale yazılmaz:

   ```
   gh auth login --hostname github.com --git-protocol https --web --scopes workflow
   ```

3. **İş akışı dosyaları** (`radar.yml`, `testler.yml`) depoda `.github/workflows/` altında hazırdır.

4. **`.env` dosyasını doldurun** (Telegram ve isterseniz e-posta; aşağıdaki bölümlere bakın).

5. **Önce deneyin, sonra yayınlayın:**

   ```
   python -m radar yayinla --deneme
   python -m radar yayinla
   ```

Komutun yaptıkları:

- **Yayın öncesi güvenlik taraması:** Depoya girecek her dosyada `.env`'deki anahtar, sohbet kimliği,
  şifre ve e-posta değerleri, bilinen anahtar biçimleri (Telegram, GitHub, özel anahtar…), kişisel klasör
  yolunuz ve kişisel e-postanız aranır. Tek bulgu varsa hiçbir şey gönderilmez ve hangi satır olduğu
  (değerin kendisi değil) gösterilir.
- **Gizli kimlik:** Commit kişisel e-postanızla değil, GitHub'ın `noreply` adresiyle yapılır.
- **Depo ve anahtarlar:** Herkese açık depo oluşturulur, dosyalar gönderilir, `.env`'deki değerler
  GitHub Secrets'a yazılır, `PANEL_URL` tanımlanır ve GitHub Pages açılır.
- **Sıkılaştırma:** Ayrıntısı aşağıdaki Güvenlik bölümünde.
- **İlk tur:** Radar hemen bir kez çalıştırılır; Telegram'a "KURULUM" mesajı gelir, panel birkaç dakika
  içinde `https://<kullanıcı-adınız>.github.io/otoyol-ucretleri/` adresinde açılır.

`.env`'yi değiştirdiğinizde (ör. yeni Telegram anahtarı) GitHub'daki anahtarları
`python -m radar yayinla --yalnizca-ayarlar` ile güncelleyin. Kod değişikliklerini de yine
`python -m radar yayinla` gönderir (her seferinde önce tarama yapılır).

Bundan sonra radar 10 dakikada bir kendiliğinden çalışır ve her değişikliği `data/` klasörüne commit olarak
kaydeder; geçmişin tamamı Git'te durur. Değişiklik yokken de yarım saatte bir panel kaydı yazılır.
Bu kayıtlar deponun "etkin" kalmasını sağlar (GitHub 60 gün hareketsiz kalan depolarda zamanlayıcıyı durdurur).
Bildirim kanalı (Telegram ya da e-posta) tanımlanmadıysa radar çalışmaz ve Actions'ta uyarı verir; böylece
hiçbir bildirim "gönderildi" sayılıp kaybolmaz.

### Özel (private) depo

`python -m radar yayinla --gizli` gizli depo oluşturur. Bu durumda:

- Actions ayda 2.000 dakika ücretsizdir. 10 dakikalık çalışma bu süreyi aşar; dış zamanlayıcıyı kurmayın ve
  `.github/workflows/radar.yml` içinde zamanlamayı saatlik yapın: `cron: "0 * * * *"`.
- GitHub Pages özel depolarda ücretsiz değildir. `radar.yml` içindeki `panel` işini silin ve paneli
  Cloudflare Pages (ücretsiz) + Cloudflare Access (50 kullanıcıya kadar ücretsiz giriş koruması) ile ya da
  kendi sunucunuzda yayınlayın. Panel için gereken dosyalar: `panel/` klasörünün tamamı ve yanında
  `data/panel.json`, `data/ucret-tablosu.json`, `data/ucret-gecmisi.json`, `data/saat-dilimleri.json` ve
  `data/yol-geometri.json`.

### Kendi bilgisayarınız ya da sunucunuz

Kamu siteleri yurt dışı IP'lerini zaman zaman engelleyebilir. KGM için bu, Frankfurt'a sabitlenmiş Cloudflare
aktarıcısıyla çözülmüştür (`tetikleyici/KURULUM.md`, "Aktarıcı (vekil)"). Başka bir kaynak `kaynak-testi` ile
yerelde okunduğu hâlde GitHub'da "KAYNAK HATASI" veriyorsa siteyi `radar/fetch.py` içindeki `VEKIL_SITELERI`
listesine ve aktarıcının izin listesine ekleyin ya da radarı Türkiye'deki bir makinede çalıştırın. Ayarlar `.env`
dosyasından okunur.

- **Windows (Görev Zamanlayıcı):**

  ```
  schtasks /create /sc minute /mo 30 /tn "Tarife Radari" /tr "cmd /c cd /d %USERPROFILE%\Desktop\otoyol && .venv\Scripts\python.exe -m radar calistir >> radar.log 2>&1"
  ```

- **Linux (cron):**

  ```
  */30 * * * * cd /opt/otoyol && .venv/bin/python -m radar calistir >> radar.log 2>&1
  ```

Panel için `python -m radar panel` ya da klasörü herhangi bir web sunucusuyla yayınlamak yeterlidir.

## Güvenlik

Proje herkese açık bir depoda güvenle çalışacak şekilde hazırlandı (son denetim: Kasım 2026; `bandit`,
`detect-secrets` ve `pip-audit` ile tarandı, bilinen açık yok).

**Herkese açık depoda görünenler:** kod, ayar dosyaları (izlenen siteler, geçişler), `data/` kayıtları
(kamuya açık ücret bilgileri) ve Actions günlükleri. **Görünmeyenler:** Telegram anahtarı ve sohbet
kimlikleri, e-posta adresleri ve şifreler. Bunlar yalnızca bilgisayarınızdaki `.env` dosyasında (`.gitignore`
ile depo dışında) ve GitHub Secrets'ta şifreli durur. GitHub, Actions günlüklerinde bu değerleri `***` ile
gizler; radar ayrıca hata mesajlarındaki anahtarları kendisi de maskeler.

**Telegram'dan size kimse ulaşamaz:**

- Radar Telegram'a yalnızca mesaj gönderir, gelen mesajları hiç okumaz. Bota yazan biri hiçbir şeyi
  tetikleyemez; o mesajlar size iletilmez. Bot yalnızca Secrets'taki sohbet kimliklerine yazar.
- Botun kullanıcı adı ve sohbet kimliği depoda ve panelde yer almaz; hiçbir yerde paylaşmayın.
- **BotFather ayarları** (botu kendi grubunuza ekledikten sonra):
  - `/setjoingroups` → botunuz → **Disable**: bot artık başka hiçbir gruba eklenemez.
  - `/setprivacy` → **Enable** (varsayılan): bot gruptaki sıradan mesajları görmez.
- **Bildirim grubu:** Özel grup olsun; herkese açık bağlantı ya da kullanıcı adı vermeyin, davet
  bağlantılarını iptal edin, üye eklemeyi yalnızca yöneticilere bırakın.
- **Kişisel hesabınız:** Telegram'da Ayarlar → Gizlilik ve Güvenlik bölümünde telefon numaranızı
  "Kimse" yapın ve sizi gruplara ekleyebilecek kişileri "Kişilerim" ile sınırlayın.

**Anahtar sızarsa:** BotFather'da `/revoke` ile yeni anahtar alın (eskisi anında geçersiz olur), `.env`'yi
güncelleyip `python -m radar yayinla --yalnizca-ayarlar` çalıştırın. E-posta için uygulama şifresini silip
yenisini oluşturun.

**Depo ayarları** (`python -m radar yayinla` uygular):

- Issue, wiki, proje ve tartışma bölümleri kapalı; yabancıların yorum ve PR açması 6 ay kapalı (süre
  dolunca `--yalnizca-ayarlar` ile yenileyin).
- Actions yalnızca GitHub'ın kendi eylemlerini çalıştırır; varsayılan yetki yalnızca okuma, her iş yalnızca
  ihtiyacı olan yetkiyi alır. Testler hiçbir gizli bilgiye erişmez.
- GitHub'ın gizli bilgi taraması ve gönderim koruması açık: GitHub'ın tanıdığı türde bir anahtar
  gönderilmeye kalkılırsa gönderim durdurulur (Telegram anahtarlarını radarın kendi yayın taraması yakalar).
- Ana dal silinemez ve geçmişi değiştirilemez; bağımlılık güvenlik uyarıları açık.

**Panel ve yerel sunucu:** Panel, içerik güvenlik politikası (CSP) ile yalnızca kendi dosyalarını ve
OpenStreetMap harita karolarını yükler. Kaynak sitelerden gelen bağlantılar yalnızca `http(s)` ise
tıklanabilir. `python -m radar panel` yalnızca bu bilgisayardan erişilebilir ve yalnızca panel dosyalarını
verir; `.env` ve diğer kayıtlar sunulmaz.

**E-posta:** Sunucu sertifikası her zaman doğrulanır; şifreli bağlantı kurulamazsa gönderim yapılmaz.

**Bağımlılıklar:** Doğrudan paketler `requirements.in` dosyasındadır; `requirements.txt` bundan üretilir ve alt bağımlılıklar dahil her paketi sürüm ve SHA-256 hash ile sabitler. GitHub turu `pip install --require-hashes` ile kurar: hash tutmayan dosya kurulmaz. Tek istisna `tzdata`dır (saat dilimi izleme için her turda en son sürüme yükseltilir). GitHub Actions adımları da etiketle değil, commit SHA ile sabitlenmiştir.

**GitHub hesabınız için öneriler:** İki adımlı doğrulamayı açın. Settings → Emails bölümünde
"Keep my email addresses private" ve "Block command line pushes that expose my email" seçeneklerini
işaretleyin.

## Saat dilimi izleme

Radar, dünya saat dilimlerini de izler. Kaynak, Windows, Android, iOS ve Linux'un da güncellendiği resmî
**IANA saat dilimi veritabanı**dır (Python'da `tzdata` paketi). GitHub Actions her turda paketi en son sürüme
yükseltir. Yeni sürüm geldiğinde her bölgenin önümüzdeki 400 gündeki UTC farkı ve yaz saati geçişleri önceki
sürümle karşılaştırılır (`data/saat-dilimleri.json`). Farklılaşan ülkeler tek mesajla bildirilir, örneğin:

> Paraguay (America/Asuncion): Şu andan itibaren UTC-03:00; eski kurala göre UTC-04:00 olacaktı. Yaz saati yok, sabit.

Üst çubuktaki **Saat dilimleri** düğmesi (telefonda Duyurular → Saat dilimleri → Tüm ülkeleri gör) bütün ülkeleri
şu anki UTC farkı, yerel saati ve sonraki yaz saati geçişiyle listeler; Türkçe ülke adı, şehir ya da `UTC+3` ile
aranır ("5:30" ve "+5.5" aynı farktır). Son sürümlerde değişen bölgeler en üstte "eski → yeni" farkıyla görünür;
ülkeler yıldızla sabitlenir (bu cihazda), çok bölgeli ülkeler açılır grup olarak gelir, A–Z ya da UTC farkına göre
sıralanır; Türkiye'ye göre fark ("6 sa geri") ve IANA sürüm geçmişi gösterilir. İlk turda bir kez "izleme başladı"
mesajı gelir. Kapatmak için `config/settings.yaml` içinde `saat_dilimi_izle: false` yapın.

## Bildirimler

| Ne zaman | Kanal | Başlık |
| --- | --- | --- |
| Karar çıktığında | Telegram + e-posta | `[KARAR ÇIKTI]` |
| Karar yürürlükten sonra fark edildiyse | Telegram + e-posta | `[ACİL · KAÇIRILDI]` |
| Yürürlükten 7 ve 1 gün önce | Telegram + e-posta | `[HATIRLATMA]` |
| Yürürlük günü | Telegram + e-posta | `[BUGÜN YÜRÜRLÜKTE]` |
| Ücretsiz geçiş bittiğinde | Telegram + e-posta | `[SONA ERDİ]` |
| Açıklanan tarih değiştiğinde | Telegram + e-posta | `[TARİH DEĞİŞTİ]` |
| Karar geri çekildiğinde | Telegram + e-posta | `[İPTAL / ERTELENDİ]` |
| Bayram/yılbaşı izleme penceresi açıldığında | Telegram | `[İZLEME BAŞLADI]` |
| Yılbaşından 3 saat sonra KGM tarife belgeleri hâlâ eski tarihliyse | Telegram + e-posta | `[YENİ TARİFE GÖRÜLMEDİ]` |
| Bir ülkenin saat farkı ya da yaz saati değiştiğinde | Telegram + e-posta | `[SAAT DİLİMİ DEĞİŞTİ]` |
| Resmî Gazete'de ilgili bir madde (karar değilse) | Telegram + e-posta | `[RESMÎ GAZETE]` |
| Ücret tablosu iki denetimde üst üste KGM sorgulamasından farklı çıktığında | Teknik grup | `[DOĞRULUK DENETİMİ]` |
| Doğruluk denetimi 2 günden uzun yapılamadığında | Teknik grup | `[DOĞRULUK DENETİMİ YAPILAMIYOR]` |
| Bir kaynak 24 saatten uzun okunamadığında | Teknik grup | `[KAYNAK HATASI]` |
| Bir ücret tarifesi okunamadığında (indirilemiyorsa 24 saat sonra) | Teknik grup | `[TARİFE OKUNAMADI]` |
| KGM bir otoyolun tarifesini kaldırdığı için otoyol siteden kalktığında | Teknik grup | `[OTOYOL SİTEDEN KALKTI]` |
| Her sabah 08:00'den sonra (anlatacak bir şey varsa) | E-posta | Günlük özet |
| Pazartesi | E-posta | Haftalık özet |

WhatsApp ayarlıysa "Telegram" yazan ana bildirimlerin kopyası WhatsApp'a da gider (teknik grup hariç).

Aynı bildirim iki kez gönderilmez (`data/notifications.json`). Gönderilemeyen bildirim bir sonraki turda
yeniden denenir. Okunan bilgide belirsizlik varsa mesaja ve panele etiket eklenir (ör. "Kapsamı kontrol et":
duyuru "köprü ve otoyollar" gibi genel bir ifade kullanmış; "Saatleri kontrol et": saat yazmıyor,
bayram günleri varsayıldı; "Bitişi kontrol et": bitiş yazmıyor, yalnız o gün ücretsiz sayıldı; "Olağan dışı değişim": düşüş ya da %100'ün üzerinde artış).

## Ayarlar

- **Bayram tarihleri:** `config/calendar.yaml` içindeki 2027 bayram tarihleri yaklaşıktır. Diyanet'in dini
  günler takviminden doğrulayın ve her yıl yeni yılın dönemlerini ekleyin.
- **Yeni geçiş:** `config/crossings.yaml` dosyasına `id`, `name`, `aliases` ekleyin. KGM listesinde PDF'i
  varsa `tariff_match` alanına dosya adındaki ifadeyi yazın (ör. `YSSKoprusu`).
- **Yeni kaynak:** `config/sources.yaml`. Haber akışları (Google News RSS) kapalı gelir; kullanım koşullarını
  kontrol ettikten sonra `enabled: true` yapabilirsiniz. Haberler tek başına karar sayılmaz, aynı tarihi
  veren iki bağımsız haber gerekir.
- **Hatırlatma günleri, özet saati, uyarı eşikleri:** `config/settings.yaml`.
- **Doğruluk denetimi:** `config/settings.yaml` içinde `dogruluk_denetimi` (açık/kapalı), `dogruluk_denetimi_gun`
  (sıklık) ve `dogruluk_denetimi_ornek` (her denetimde karşılaştırılan gişe çifti).
- **Harita:** Köprü ve tünel konumları `config/crossings.yaml` içindeki `konum` ve `il` alanlarındadır
  (yaklaşık; gerekirse düzeltin). Otoyol gişeleri `config/giseler.yaml` kaydındadır: otoyol kimliği altında,
  tarifedeki adıyla `ad`, `konum: [enlem, boylam]` (bilinmiyorsa `null`), `il` ve isteğe bağlı `not` ile
  `diger_adlar` (aramada ve ücret geçmişinde geçen öbür adlar, ör. Ş.Pınar için Şekerpınar).
  Değişiklik bir sonraki radar turunda `data/ucret-tablosu.json`'a yansır. Tarifeye kayıtta olmayan bir
  gişe girerse teknik gruba bir kez "GİŞE KAYDI EKSİK" uyarısı gelir; gişe hesapta seçilebilir ama
  kayda eklenene kadar haritada görünmez.

## Komutlar

| Komut | Ne yapar |
| --- | --- |
| `python -m radar calistir` | Bir radar turu. `--bildirim-yok`: göndermeden; `--deneme`: hiçbir şey yazmadan ve göndermeden; `--zaman 2026-12-31T23:00`: zamanı taklit eder |
| `python -m radar kaynak-testi` | Kaynakları dener. `--kaynak kgm-tarifeler`: tek kaynak; `--hepsi`: kapalılar dahil; `--hizli`: PDF indirmeden |
| `python -m radar test-bildirim` | Telegram ve e-postaya deneme mesajı |
| `python -m radar panel` | Paneli yerelde açar. `--ornek`: örnek veri; `--port 8080` |
| `python -m radar ucret-tablosu` | KGM tarife PDF'lerindeki gişe-gişe ücret tablolarını hemen okur, konumları gişe kaydından ekler; otoyol, gişe ve konum sayılarını ve kayıtta olmayan gişeleri yazdırır |
| `python -m radar ucret-gecmisi` | Otoyol ücretlerinin hangi tarihler arasında geçerli olduğunu listeler. Geçmiş dosyası yoksa Git'teki eski tablolardan kurar |
| `python -m radar denetim` | Ücret tablosunu KGM'nin resmî ücret sorgulamasıyla hemen karşılaştırır (kayıt yazmaz, bildirim göndermez). `--ornek 20`: örnek sayısı |
| `python -m radar durum` | Güncel ücretler, açık kayıtlar ve kaynak durumu |
| `python -m radar yayinla` | Güvenlik taramasından geçirip GitHub'da yayınlar. `--deneme`: yalnızca tarama; `--yalnizca-ayarlar`: anahtarları ve güvenlik ayarlarını yeniler; `--gizli`: gizli depo; `--depo ad`: depo adı |

Ayrıntılı günlük için komuttan önce `--ayrinti` ekleyin: `python -m radar --ayrinti calistir`

## Testler

```
pip install -r requirements-dev.txt
python -m pytest
```

Testler internete çıkmaz; sahte sayfalar ve `tests/fixtures/` altındaki PDF'lerle tam bir yılı canlandırır
(yılbaşı zammı, hatırlatmalar, bayram ücretsiz geçişi, kaynak hatası, iki haber kuralı).
GitHub'a her gönderimde de otomatik çalışır.

## Bilinen sınırlar

- **Avrasya Tüneli** sitesi 11 Aralık 2026'dan beri yalnızca Türkiye IP'lerine açık; GitHub'dan da Cloudflare
  aktarıcısından da okunamıyor. Bu yüzden `avrasya-haberler` ve `avrasya-ucretler` kaynakları kapalıdır; ücret
  değişiklikleri tünelin bağlı olduğu AYGM'nin haberlerinden ve Bing Haberler (Türkiye), AA ve TRT Haber RSS
  akışlarındaki, Avrasya Tüneli'nin adı geçen ücret haberlerinden yakalanır (`config/sources.yaml`, `yalniz`) ve tablo bildirim üzerine elle güncellenir. Erişim açılırsa iki kaynak yeniden
  açılabilir: ücretler, sitenin ücret sayfasının kendi kullandığı JSON adresinden okunur
  (`radar/avrasya.py`). Tünelin sınıfları KGM'den farklıdır: otomobil 1., minibüs 2., motosiklet 6. sınıf;
  3–5. sınıf araçlar tünelden geçemez. Gece tarifesi (00:00–04:59) ayrıca kaydedilir. Sitede yürürlük
  tarihi yazmadığından değişiklik, görüldüğü an "kontrol et" etiketiyle bildirilir.
- **Göcek Tüneli** KGM'nin tarife listesinde yoktur ve işletmecinin yayımladığı bir tarife bulunamadı. Ücretler
  basından alınmıştır, değişiklik Bing Haberler'den yakalanır ve tablo elle güncellenir. Tünelin kendi 5 sınıfı
  vardır: ilk dördü aynı numarayla, 5. sınıfı (motosiklet) KGM'nin 6. sınıfına yazılır; KGM'nin 5. sınıfı
  panelde "Tarifede yok" görünür.
- **Sazlıdere Köprüsü** (Kuzey Marmara, Nakkaş – Başakşehir) henüz açılmadı: yalnızca ücret haberleri izlenir;
  köprü listesinde, haritada ve rotada yer almaz (`config/crossings.yaml`, `panel: false`).
- **Resmî Gazete** maddeleri yalnızca başlıktan seçilir. PDF olarak yayımlanan metinlerin çoğu yazı tipi
  kodlaması yüzünden metne çevrilemez; bu maddelerde bildirimde alıntı olmaz, bağlantı verilir. Başlığında
  ilgili ifade geçmeyen düzenlemeler (ör. torba kanunlardaki bir madde) yakalanmaz. Bayram kararlarının metni resim
  olarak yayımlanır: Bakanlık kararı ayrıca duyurmazsa kapsamı ve tarihleri siteye kendiliğinden işlenmez, yalnızca
  bildirim gelir.
- **Doğruluk denetimi** yalnızca resmî sorgulamanın kapsadığı 7 KGM otoyolunda yapılabilir; köprülü ve
  yap-işlet-devret otoyollarının tabloları denetlenemez. KGM listesinde adı farklı yazılan gişeler (ör. serbest
  geçiş noktaları) atlanır.
- **Otoyol gişe tabloları** ücret hesabı için okunur, ancak otoyol ücret değişikliği bildirimi yine
  "belge değişti" düzeyindedir. Tablolardaki tuhaflıklar (ör. sütunu olmayan gişe) `uyarilar` alanına yazılır.
- Gerçek dosyada doğrulanan PDF biçimi **15 Temmuz ve FSM** tarifesidir. YSS, Osmangazi ve 1915 Çanakkale
  PDF'lerinin okunup okunmadığını `kaynak-testi` gösterir; okunamazsa değişiklik yine bildirilir ama kayıt
  "Değerler okunamadı" etiketi alır ve ücretler tabloya yazılmaz.
- KGM PDF'lerindeki ikinci ücret sütununun anlamı belirsiz; yalnızca ilk sütun (KDV dahil geçiş ücreti) alınır.
- Sitelerin tasarımı değişirse okuma bozulabilir. Bu durumda teknik gruba "KAYNAK HATASI" gelir;
  `python -m radar kaynak-testi` sorunu gösterir.
- Bayram tarihleri yaklaşık girilmiştir (yukarıdaki Ayarlar bölümüne bakın).
- **Haritadaki gişeler** KGM tarifesinden, konumları `config/giseler.yaml` kaydından gelir. Kayıt Kasım
  2026'da tarifedeki sıra ve km'lerle tek tek denetlenerek hazırlandı; 202 gişenin hepsi konumlu. Hereke iki ayrı
  gişedir: Batı Hereke yalnızca İstanbul, Doğu Hereke yalnızca Ankara yönünde kullanılır. OSM'de gişe binası bulunamayan 3 gişenin (Liman, Küçükılıçlı, Ağaçlı) konumu tahminidir; kayıtta
  notları "Tahmini konum" diye başlar ve gerekçeyi yazar. Konumsuz gişe haritada görünmez; testler buna izin
  vermez.
- **Harita altlığı** OpenStreetMap'in ücretsiz karo sunucusundan gelir. Birkaç kişilik bir ekip paneli için
  uygundur; paneli çok sayıda kullanıcıya açarsanız OpenStreetMap'in kullanım koşulları gereği başka bir
  karo sağlayıcısına geçmek gerekir.

## Sonraki faz

Şehir taksi tarifeleri (ör. Kocaeli açılış/km ücreti) bu yapının üzerine eklenecek: belediye ve UKOME
karar sayfaları yeni kaynak olarak tanımlanacak, ücretler aynı tarihli kayıt yapısında tutulacak.
