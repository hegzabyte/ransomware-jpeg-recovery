# Ransomware JPEG Recovery

Recover JPEG photos and AVI videos that were encrypted by ransomware, without the decryption key and without paying the ransom.

**Türkçe kullanım kılavuzu:** [KULLANIM.md](KULLANIM.md)

Some ransomware families encrypt only the first ~100 KB of each file to finish faster. One example is **Paymen45**, which appends a random extension such as `.g8R4rqWIp9` and leaves a `readme.txt` ransom note in every folder. In a typical camera photo more than 95% of the image data survives. This tool rebuilds the destroyed JPEG header from that surviving data and writes a new, viewable file.

The encryption is not broken. The encrypted region (the top strip of each image and the EXIF metadata) is lost and gets cropped.

## Results

On a real Paymen45 infection, the tool recovered 104 of 104 Nikon DSLR photos (16 MP, original and re-edited) and 3 of 3 AVI ultrasound clips. Each photo lost a 24–96 px strip at the top.

## Requirements

- Python 3.9 or later
- numpy
- ffmpeg (optional): used to detect the video codec and export `.mp4` files

## Usage

```bash
pip install -r requirements.txt
python recover.py /path/to/encrypted/folder
```

On Windows, drag the folder onto `recover.bat`.

Recovered files go to `<folder>_recovered/`, along with a `report.txt` that lists the result for every file. The original files are never modified.

```
usage: recover.py [-h] [-o OUTPUT] [--color {auto,photo,dark}] paths [paths ...]

  -o, --output   output folder (default: <folder>_recovered)
  --color        'photo' for camera pictures, 'dark' for screenshots and ultrasound images
```

## How it works

1. **Locate the intact data.** The tool finds where the encrypted region ends by looking for byte sequences that are invalid inside JPEG entropy-coded data.
2. **Re-synchronise the stream.** It decodes the surviving stream with the standard Huffman tables, trying every bit offset and MCU phase until the data decodes cleanly to the end-of-image marker.
3. **Recover the geometry.** It uses autocorrelation of DC coefficients across block rows to find the image width and the row boundary, then works out the chroma subsampling (4:2:2, 4:2:0, 4:4:4 or grayscale) and the orientation.
4. **Estimate the quantization tables.** It infers them from the dynamic range of the DC coefficients.
5. **Restore brightness and colour.** It solves for the lost absolute DC levels using RGB gamut constraints and a neutral-highlight assumption.
6. **Write a new file.** It writes a new header, re-encodes the first MCU and copies the remaining entropy data bit-exactly, with no re-compression.
7. **Rebuild videos.** For AVI files, it rebuilds the RIFF header from the intact `idx1` index and keyframes. The codec and resolution are verified with ffmpeg.

## Limitations

- Files smaller than about 100 KB are fully encrypted and cannot be recovered.
- Progressive JPEGs and JPEGs with optimized (non-standard) Huffman tables are not supported.
- Ransomware that encrypts whole files is out of scope.
- Brightness and colour are estimated and may differ slightly from the original.
- The first frames of each video are lost, and playback speed defaults to 25 fps.

## FAQ

**Can files encrypted by Paymen45 (`.g8R4rqWIp9`) be recovered for free?**
Photos and videos larger than about 100 KB usually can, because only their beginning is encrypted.

**Does it work with other ransomware?**
It may work with any family that uses partial or intermittent encryption and leaves the rest of the file untouched. Check `report.txt` after a run.

**Is it safe to run?**
The tool only reads the encrypted files and writes new copies. Run it on a clean machine, not on the infected one, and do not open executables or scripts found in the affected folders.

## Türkçe

Fidye virüsünün (ransomware) şifrelediği JPEG fotoğrafları ve AVI videoları, fidye ödemeden ve şifre anahtarı olmadan kurtaran araç. Paymen45 gibi bazı virüsler dosyaların yalnızca ilk ~100 KB'ını şifreler. Bu durumda fotoğrafın büyük kısmı sağlam kalır ve bu araç fotoğrafı yeniden açılabilir hale getirir.

Kullanmak için Python'u kurun, şifreli klasörü `recover.bat` dosyasının üzerine sürükleyin. Kurtarılan dosyalar `<klasör>_recovered` klasörüne yazılır. 100 KB'tan küçük dosyalar kurtarılamaz. Fotoğrafın en üst şeridi ile tarih ve makine bilgisi (EXIF) kaybolur.

Kurulum, kullanım ve sorun giderme adımları için **[Türkçe kullanım kılavuzuna](KULLANIM.md)** bakın.

## License

MIT
