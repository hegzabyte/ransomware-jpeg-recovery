# Kullanım Kılavuzu (Türkçe)

Bu kılavuz, fidye virüsü (ransomware) tarafından şifrelenmiş fotoğraf ve videolarını kurtarmak isteyen kullanıcılar için hazırlandı. Teknik bilgi gerekmez.

## İçindekiler

1. [Bu araç bana uygun mu?](#1-bu-araç-bana-uygun-mu)
2. [Başlamadan önce: güvenlik](#2-başlamadan-önce-güvenlik)
3. [Kurulum](#3-kurulum)
4. [Dosyaları kurtarma](#4-dosyaları-kurtarma)
5. [Sonuçları kontrol etme](#5-sonuçları-kontrol-etme)
6. [Videolar](#6-videolar)
7. [Komut satırı seçenekleri](#7-komut-satırı-seçenekleri)
8. [Sorun giderme](#8-sorun-giderme)
9. [Sık sorulan sorular](#9-sık-sorulan-sorular)

---

## 1. Bu araç bana uygun mu?

Araç, dosyaların **yalnızca başını** şifreleyen fidye virüsleri için çalışır. Aşağıdaki işaretler sizin durumunuza uyuyorsa büyük ihtimalle işe yarar:

- Dosya adlarının sonuna rastgele bir uzantı eklenmiş. Örnek: `DSC_3593.JPG.g8R4rqWIp9`
- Klasörlerde `readme.txt` adlı bir fidye notu var. Notta "Dear user! Your computer is encrypted!" ve Bitcoin ile ödeme talebi yazıyor (Paymen45).
- Şifreli dosyaların boyutu, şifrelenmeden önceki haline yakın. Örneğin 5 MB'lık bir fotoğraf hâlâ yaklaşık 5 MB.

Desteklenen dosyalar:

| Dosya türü | Durum |
|---|---|
| JPEG fotoğraflar (`.jpg`, `.jpeg`) | Desteklenir |
| AVI videolar | Desteklenir (MS-MPEG4 / DivX 3 / WMV) |
| 100 KB'tan küçük dosyalar | Kurtarılamaz (tamamı şifrelenmiştir) |
| Word, Excel, PDF, MP4 vb. | Desteklenmez |

> **Not:** Araç şifreyi kırmaz. Şifrelenen bölüm (fotoğrafın en üstündeki ince şerit ile tarih ve makine bilgisi) kalıcı olarak kayıptır. Fotoğrafın geri kalanı orijinal kalitesiyle geri gelir.

## 2. Başlamadan önce: güvenlik

- **Aracı virüslü bilgisayarda çalıştırmayın.** Şifreli dosyaları USB bellek ile temiz bir bilgisayara kopyalayın ve aracı orada çalıştırın.
- Şifreli klasörlerde `.exe`, `.bat`, `.js`, `.vbs`, `.scr` uzantılı tanımadığınız dosyalar varsa **açmayın** ve kopyalamayın.
- Virüslü bilgisayarda kayıtlı şifreleriniz (e-posta, sosyal medya, banka, e-Devlet) varsa, bunları **temiz bir cihazdan** değiştirin. Bazı fidye virüsleri şifre çalan programlarla birlikte gelir.
- Orijinal şifreli dosyaları silmeyin. Araç onlara dokunmaz, sonuçları ayrı bir klasöre yazar.

## 3. Kurulum

Kurulum bir kere yapılır.

### 3.1 Python'u kurun

1. [python.org/downloads](https://www.python.org/downloads/) adresinden Python'un güncel sürümünü indirin.
2. Kurulumun ilk ekranında **"Add python.exe to PATH"** kutusunu mutlaka işaretleyin.
3. "Install Now" ile kurulumu tamamlayın.

### 3.2 Aracı indirin

1. Bu sayfanın üstündeki yeşil **Code** düğmesine tıklayın.
2. **Download ZIP** seçeneğini seçin.
3. İnen ZIP dosyasına sağ tıklayıp **Tümünü ayıkla** deyin. Örneğin masaüstüne çıkarabilirsiniz.

### 3.3 (İsteğe bağlı) Videolar için ffmpeg

AVI videoları da kurtarmak istiyorsanız ffmpeg kurmanız önerilir:

1. Başlat menüsüne `cmd` yazıp **Komut İstemi**'ni açın.
2. Şu komutu yazın ve Enter'a basın:
   ```
   winget install ffmpeg
   ```
3. Kurulum bitince Komut İstemi'ni kapatıp açın.

ffmpeg olmadan da videolar kurtarılır, ancak video formatı otomatik doğrulanmaz ve `.mp4` kopyası oluşturulmaz.

## 4. Dosyaları kurtarma

### En kolay yol: sürükle bırak

1. Şifreli dosyaların olduğu klasörü bulun.
2. Bu klasörü fareyle tutup, aracın klasöründeki **`recover.bat`** dosyasının üzerine bırakın.
3. Siyah bir pencere açılır. İlk çalıştırmada gerekli kütüphane (numpy) otomatik kurulur. Bunun için internet bağlantısı gerekir.
4. Her dosya için bir satır görürsünüz:
   ```
   [5/9] OK     DSC_3593.JPG.g8R4rqWIp9 -> 3264x4848, 4:2:2, intact data from byte 102400 (2.2s)
   ```
5. "Done" yazısını görünce işlem bitmiştir. Fotoğraf başına birkaç saniye sürer.

### Alternatif: klasör yolunu yapıştırma

1. `recover.bat` dosyasına çift tıklayın.
2. Şifreli klasörün yolunu kopyalayın. Bunun için klasöre Shift + sağ tık yapıp **Yol olarak kopyala**'yı seçin.
3. Pencereye yapıştırıp Enter'a basın.

## 5. Sonuçları kontrol etme

Kurtarılan dosyalar, şifreli klasörün yanında oluşan **`<klasör adı>_recovered`** klasörüne yazılır. Örnek:

```
Masaüstü\
├── Fotograflar\                ← şifreli dosyalar (dokunulmaz)
└── Fotograflar_recovered\      ← kurtarılan dosyalar
    ├── DSC_3593.jpg
    ├── DSC_3594.jpg
    └── report.txt
```

`report.txt` dosyasında her dosyanın sonucu yazar:

| Durum | Anlamı |
|---|---|
| `OK` | Dosya kurtarıldı |
| `FAILED` | Dosya kurtarılamadı. Yanında nedeni yazar. |
| `ERROR` | Beklenmeyen bir hata oluştu. Lütfen bir [Issue](../../issues) açın. |

Kurtarılan fotoğraflarda şunları görmeniz normaldir:

- Fotoğraf orijinalinden birkaç piksel kısadır, çünkü en üst şerit kırpılmıştır.
- Fotoğraf özelliklerinde çekim tarihi ve makine bilgisi yoktur.
- Renk ve parlaklık, orijinalden çok az farklı olabilir.

## 6. Videolar

- Videolar `.avi` olarak kurtarılır. ffmpeg kuruluysa ayrıca her yerde açılan bir `.mp4` kopyası da oluşturulur.
- Videonun ilk birkaç saniyesi şifreli bölümde kaldığı için kayıptır.
- Oynatma hızı bilgisi de kayıp olduğundan 25 kare/sn varsayılır.
- `.avi` dosyası açılmazsa [VLC Media Player](https://www.videolan.org/) ile deneyin.

## 7. Komut satırı seçenekleri

İleri düzey kullanıcılar aracı doğrudan komut satırından çalıştırabilir:

```bash
python recover.py "C:\yol\sifreli_klasor"
python recover.py dosya1.JPG.g8R4rqWIp9 dosya2.AVI.g8R4rqWIp9
python recover.py "C:\yol\sifreli_klasor" -o "D:\Kurtarilanlar"
python recover.py "C:\yol\sifreli_klasor" --color dark
```

| Seçenek | Açıklama |
|---|---|
| `-o KLASÖR` | Sonuçların yazılacağı klasör |
| `--color auto` | Renk ayarını otomatik seçer (varsayılan) |
| `--color photo` | Normal fotoğraflar için |
| `--color dark` | Siyah arka planlı görüntüler için (ekran görüntüsü, ultrason) |

Ultrason ya da ekran görüntüsü gibi siyah arka planlı görüntüler renk kaymasıyla çıkarsa, `--color dark` ile tekrar deneyin.

## 8. Sorun giderme

**"python tanınmıyor" ya da "'py' is not recognized" hatası**
Python kurulurken "Add to PATH" işaretlenmemiştir. Python'u kaldırıp bu kutuyu işaretleyerek yeniden kurun.

**numpy kurulamıyor**
İnternet bağlantınızı kontrol edin. Komut İstemi'nde `python -m pip install numpy` komutunu elle çalıştırmayı deneyin.

**`FAILED ... file is fully encrypted`**
Dosya 100 KB'tan küçük ve tamamı şifrelenmiş. Bu dosya kurtarılamaz.

**`FAILED ... could not decode the intact data`**
Fotoğraf özel bir programla (ör. Photoshop "Web için kaydet") kaydedilmiş ya da progressive JPEG olabilir. Bu türler şu an desteklenmiyor.

**Fotoğraf yana kaymış ya da ikiye bölünmüş görünüyor**
Görüntü boyutu yanlış tahmin edilmiş olabilir. Lütfen `report.txt` içeriğiyle birlikte bir [Issue](../../issues) açın.

**Renkler soluk ya da fazla koyu**
`--color photo` ya da `--color dark` seçenekleriyle tekrar deneyin.

## 9. Sık sorulan sorular

**Fidye ödemeli miyim?**
Fidye ödemek dosyalarınızı geri alacağınızın garantisi değildir ve saldırganları destekler. Önce bu aracı deneyin.

**Araç virüsü temizler mi?**
Hayır. Bu araç yalnızca dosyaları kurtarır. Virüslü bilgisayarı temizlemek için Windows'u sıfırdan kurmanız önerilir.

**Fotoğraflarım bir yere gönderiliyor mu?**
Hayır. Araç tamamen sizin bilgisayarınızda çalışır ve internete bağlanmaz. Tek istisna, ilk kurulumda numpy kütüphanesinin indirilmesidir.

**Fotoğraflarda yapay zeka ile düzenleme yapılıyor mu?**
Hayır. Fotoğrafın sağlam kalan verisi olduğu gibi aktarılır. Kayıp şerit doldurulmaz, kırpılır.

**Paymen45 dışındaki virüslerde çalışır mı?**
Dosyaların yalnızca başını şifreleyen diğer virüslerde de çalışabilir. Denemekten zarar gelmez, çünkü orijinal dosyalar değiştirilmez.

---

Sorun yaşarsanız ya da önerileriniz varsa [Issues](../../issues) bölümünden bildirebilirsiniz. Lütfen kişisel fotoğraflarınızı herkese açık şekilde paylaşmayın.
