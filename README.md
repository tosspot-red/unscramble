# unscramble

Sorts files back into torrent folders after a rename mess.

Imagine you added your precious downloads to a media library, only to discover that it moved and renamed your files into its own folders.
Maybe it thought you wanted to have everything renamed according to artist/title tags.
But now your BitTorrent client doesn't see the files and can't seed the torrents anymore.
You want to reverse this, so the files are put back where the BitTorrent client expects them.

If the files themselves are unmodified (contents and lengths are preserved), and you have the .torrent files, this script can undo the mess.

## Requirements

- install [Python](https://wiki.python.org/python/getting-started/BeginnersGuide/Download.html)
- install [fastbencode](https://pypi.org/project/fastbencode/)
  - usually one of:
    - python -m pip install fastbencode
    - sudo apt-get install python3-fastbencode
- download [unscramble.py](https://raw.githubusercontent.com/tosspot-red/unscramble/refs/heads/main/unscramble.py)

## Usage

Open a shell (e.g. Windows-R powershell) and run
```
python unscramble.py -V torrents-dir files-dir output-dir
```

This will read all .torrent files from torrents-dir and scan all files in files-dir.
It will iterate over all .torrent files and print what files it found and what their proper folder and file names are.
It won't actually modify (rename, move) anything.

Once you've verified the results, run
```
python unscramble.py -R -V torrents-dir files-dir output-dir
```

This will move all completely identified files to output-dir, with proper folder and file names, such
that they can be added to a BitTorrent client. Unidentified files are left unmodified where they are.

Omitting -V skips the complete verification. This is faster, but is only recommended when you are sure
that no files have been modified or deleted. Without -V, a file can get assigned to a torrent based on
only its size, e.g. if a torrent needs a file of a specific size and there is only one such file, it
is assumed to match. Imagine the case where there were originally two different files of the same size,
for two different torrents. If one of them has been deleted, the remaining one might get assigned to
either of the torrents, possibly the wrong one, depending on which is processed first.

Adding -d makes the output (much) more verbose.

## How it works

A .torrent file contains (among other things)
- a folder name
- a list of files with
  - file name (including sub-folder names)
  - exact file size
- a list of pieces, which are hashes over sections of files

The most simple strategy to find all files associated with a torrent is to search for files of exactly the right sizes.
If there is exactly one set of files that perfectly matches the right sizes, that's a quick win.

When there are multiple files of the same size, the piece hashes are used, but there is a complication:
We don't have a hash over each entire file. Instead, one hash can cover one or more sections from different files.
So, we first calculate which files' sections are part of each piece. Then, for each file, assemble all possible candidates with exactly
the right file size.
Then iterate over all possible combinations, read the candidates' sections, and compare the resulting hash with the expected value from the piece.

### Illustration

When a .torrent file is created, a piece size is chosen. All files included in the torrent are concatenated
in some (we must presume random) order. The concatenation is split into pieces of equal piece size.
Each piece overlaps with one or more files:
```
          +--------------------+
          | piece #10    256KB |
+-------------+-------------+-------------+
| fileA 110KB | fileB 190KB | fileC 140KB |
+-------------+-------------+-------------+
          | SHA-1 0xABCD012345 |
          +--------------------+
```
In this example, the piece size is 256KB, and we are looking at piece number 10 of many.
It overlaps with the end of fileA, fully contains fileB, and overlaps with the start of fileC.
The exact amount of overlap, i.e. how many bytes of the end of fileA and of the start of fileC are inside the piece,
can be calculated. We know the exact size of all files, including fileA, fileB, and fileC.

From all of the files found in the files-dir, we select candidates for each of fileA, fileB, and fileC, based
on exactly matching file sizes. Each file can have one or more candidates.

Let's assume there are two candidates for fileA (file1 and file2), three for fileB (file3, file4, and file5) and
just one for fileC (file6). We read the following data to calculate a SHA-1 hash:

  1. file1 offset 80KB length 30KB, file3 offset 0 length 190KB, file6 offset 0 length 36KB
  2. file1 offset 80KB length 30KB, file4 offset 0 length 190KB, file6 offset 0 length 36KB
  3. file1 offset 80KB length 30KB, file5 offset 0 length 190KB, file6 offset 0 length 36KB
  4. file2 offset 80KB length 30KB, file3 offset 0 length 190KB, file6 offset 0 length 36KB
  5. file2 offset 80KB length 30KB, file4 offset 0 length 190KB, file6 offset 0 length 36KB
  6. file2 offset 80KB length 30KB, file5 offset 0 length 190KB, file6 offset 0 length 36KB

This represents all possible combinations in this case.

If one of these combinations reproduces the correct SHA-1 hash, we can deduce that the corresponding
candidate for fileB must be the right one. Note that this deduction is only valid here because
fileB is completely inside the piece: any wrong byte in the file would produce a wrong hash.

The same does not hold for the corresponding candidates for fileA and fileC: since only parts
of them lie inside the piece, we wouldn't notice a wrong byte outside the piece.

It's actually possible that more than one combination match the hash, e.g. when file1 and file2
have the same end but are otherwise different. Or when file1 and file2 are completely equal.

To be sure file1 is the right one, it must produce the right hash in all pieces it is part of.

Further, if there is only a single combination producing the right hash for one piece,
all candidates must be right, even if they are only partly inside the piece: any other
file which is right would have produced another passing combination.

Also, the torrent may contain several files of the same size. These will therefore each
have the same candidates initially. Since a torrent cannot contain the same file
multiple times, each candidate can only be right for one file at most. If it's right
for one, it must be wrong for all others.

Through such deductions, applied to all pieces, repeatedly, candidates for files can
be eliminated until only one candidate remains for each file.

## When it fails

In the worst case, many small files fall into the same piece, and the number of possible combinations gets too big to iterate.

## What if there are multiple identical files?

This can happen both within the same torrent (e.g. the same cover.jpg is also found as Artwork/scan.jpg) and across different
torrents (e.g. a V0 and 320 both contain the same cover.jpg). We simply spread duplicates among involved torrents, they're
identical.

## What if two otherwise different files have sections with identical contents?

They are correctly assigned to their respective torrents. First, candidates must have the exact same size.
Second, if the two files are both candidates in one context, they will both be candidates in every other context as well. 
Hence, the otherwise different parts will be checked as well. Each part will only pass verification in one torrent.

## Example

For this example run, I picked 10 random torrents from my seed base. All files were renamed to their SHA-1 hash and put into a single folder test-files.
The torrents where renamed similarly and put into folder test-torrents.

```
$ ./unscramble.py -d test-torrents test-files test-out
searching test-torrents for torrents...
found 10 torrents
searching test-files for files...
found 286 files
10 torrents remaining
test-torrents/46a2ea7e04fdeb829b64d97ba4cbd3059adda751.torrent
  Mank - Isbjorn (2008) [mankymusic010] [FLAC]
  complete solely based on sizes
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/01 Quiditty, The Dream-Sea.flac
      test-files/ee6fd8814d4eac4858eb86b026b507d06151c3b7
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/02 Remembering Winter's Past.flac
      test-files/2c5fd363d2b8c0d02f433a8d07bb4a981269ad75
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/03 Revontulet.flac
      test-files/6517aa8d2df7391febd6ee7a0084999c45147c97
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/04 Novaya Zemlya.flac
      test-files/f06113a375bf26403b6e99e53eb76dea0a5a1543
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/05 Into The Vilkitsky Strait.flac
      test-files/7bfa2046272977748ddea79f2ebfea43db402240
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/06 Cryoseism.flac
      test-files/2a380d41efb97d644ddbc242f7cb943121be3366
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/07 Diamond Dust.flac
      test-files/092cc701248aa7e3c3503029b0fd22282c46b2a9
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/08 Icebow.flac
      test-files/f0ae98d4cc3a0bf1359943a0e3d0e5fd29acd677
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/09 Firn.flac
      test-files/455e9cd88fc42b158f8cdf4697c40b51efeb4c44
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/10 Immacolata Rising.flac
      test-files/fee3d4e04da3423998a73911ccce7faeadb3933d
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/11 Svalbard.flac
      test-files/9692597e2c7be311a8e929490de71d11b548b2b4
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/12 Ephemeris.flac
      test-files/f0dd87903e49a67fe0fff6dac3f8f74ecc788b88
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/13 Iad Uroboros.flac
      test-files/a1ac338e3147a33265b73ff29afe50a0d4e95040
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/Isbjorn.cue
      test-files/6fcebccda3889fcdc477d756dade9b0cb9c58abc
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/Mank ‎ - Isbjorn.log
      test-files/c533fea25309e355d98aa6bdff512524e441b831
    Mank - Isbjorn (2008) [mankymusic010] [FLAC]/cover.jpg
      test-files/49725e7d77eaa73a5a73b2230087268eb991f09b
test-torrents/f6d7871a5569339be9a36321928153b4572e3a79.torrent
  Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]
  complete solely based on sizes
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/101 Emo Cman Nkranfo.flac
      test-files/c600766c685bd687470569c10b5ad65a8596d902
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/102 Cbarima AkapE.flac
      test-files/72ec064f757b4d4c6782d2e7a183b1a48cef4103
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/103 AnfrE Rehyew Oo!.flac
      test-files/b47043bd7a548aa5d5377baa9c568d3890d8d8a1
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/104 Akcle Mo Oo!.flac
      test-files/2eff69f717ec6baf7c28ee784503e27ae3bbc6ee
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/105 YEnko YEnko YEahu No Oo.flac
      test-files/286b337aa313ded3256832021b34481edc41247e
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/106 Cbaakc AsEm M'adi M'adi Fo.flac
      test-files/cc90cb7cb008e028a0c0e35aef597aa9b0a421f9
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/107 Asem A Cnnye No Na.flac
      test-files/a163e0ae3f1b04d2acda94d031f5318c66a0ef5f
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/108 Ekua Se M'abc Wo Din.flac
      test-files/0ebfd4647ff778126bf9b069ea4553ec321e030b
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/109 Kwao Ee.flac
      test-files/305ce0db39307de7028249174d7989c2fdabe6a4
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/201 Asafo WoyE Nam.flac
      test-files/16dfd520af1546951fd861e2b713755a2c266ef5
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/202 Ee Kctu Bra Oo.flac
      test-files/932a295115dde3e31a509ceb40b65e53b1ddee50
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/203 Yaanom Monsc Mu Oo.flac
      test-files/27682bf7a7e558a87f3f4f060df47b2b2191a3d6
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/204 EyE Odikro Na M'aba Wo Flee.flac
      test-files/fef8bf54b8163ea9477bde09a3fe26837ea0c6ea
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/205 YE Ara YEnam Oo.flac
      test-files/1589098c030ec0bf15ced318143d1093225b6623
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/206 Nam Ewia.flac
      test-files/9c9177d6fbfd486265e42ef2e3241179f2b09367
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/207 Mekcka Mabomu Oo.flac
      test-files/15af871c10ab76dd124dddab8f889c0157524db9
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/208 Me Baa Ha AkyE Oo.flac
      test-files/450b7c65071b747610f18478dc8e9cbc49b36333
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/209 Nam Nyaa.flac
      test-files/df059050979ba22ceab4c4cb73dfc816b434b1f1
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/210 EkE Enadzi Ntslcshi Ee!.flac
      test-files/f7c5939501d53225e4b40153d21878d6fb2ab357
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/211 Owuo Nni Monna Ee.flac
      test-files/2a4437da0ad0a6236703b129c6ac2522891a0ea1
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/FW04291.jpg
      test-files/4604951d7cfb9312564cf06c2cfddd1ca2b53f45
    Various Artists - Music of the Ga People of Ghana - Adowa, Vol. 1 (1978){FW04291}[WEBFLAC]/FW04291.pdf
      test-files/2387f57ee33bf2e99ebef3d625dde86cff5de54f
test-torrents/b7ebec093c128966a227f401af68cfe66d79a3de.torrent
  Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]
  complete solely based on sizes
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/01 Angels We Have Heard on High.flac
      test-files/0744abf7a4f713c9713068444717afd056942637
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/02 This Christmas.flac
      test-files/cbc08fb90b43f846940a5fc9b06a16069d4c0551
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/03 My Grown-Up Christmas List.flac
      test-files/1f06f9389a00e7b089cd8b482db7ab8fd079ac5c
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/04 The Lord Will Make a Way.flac
      test-files/79eaebd9377328b3b6ab12ab01f29dd88993561d
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/05 Silent Night.flac
      test-files/3b644c6420d6950103a1326a748e52f169b8eb9c
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/06 Ave Maria.flac
      test-files/8622e4a6eb8175960fb7f8b22e60579f75609a23
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/07 Christmas Ain't Christmas (With the One You Love).flac
      test-files/bb7c9fc6cb0f6ae876eaf4ed1c6cf5a3fc23edc4
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/08 14 Angels.flac
      test-files/f9c3886c1d357af2b4bf864a76f1d9f56eda2a2f
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/09 One Night with the King.flac
      test-files/0b67746f4cf30d24cc5ce4311a85d27f36520211
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/10 Hark! The Herald Angels Sing.flac
      test-files/553be94e0685aa97a76e6685625bade98229c91b
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/11 'Twas the Night Before Christmas.flac
      test-files/9b902c5b8628f7c0adda0c6872838f2322359adf
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/folder.jpg
      test-files/f327706898ff189b7daa92e40b812cddb2d73206
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/This Christmas.cue
      test-files/e433e3b4598800049368df9cdfc24ba837a9cc4c
    Aretha Franklin - This Christmas (2008) {DMI R2 516188} [FLAC-CD]/This Christmas.log
      test-files/1f65ba0314eef7ae76914dd928d275e66977fdb7
test-torrents/bbc24720706aad1c307b539e66d2ebbf9bd2d357.torrent
  Gal Costa - India (2017) {MRBCD149} [CD FLAC]
  complete solely based on sizes
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-01 - Gal Costa - India.flac
      test-files/dc82a1f2043702e37e186808713c5ea42c64a5e6
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-02 - Gal Costa - Milho Verde (Folclore Portugues).flac
      test-files/bf24bc3b67695826c3c77327a512e2634099f3a8
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-03 - Gal Costa - Presente Cotidiano.flac
      test-files/d64308121f2eee554fa6a850527ec462c4461426
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-04 - Gal Costa - Volta.flac
      test-files/429dd0efa26a28daaeed7aff122eb4690a066dcf
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-05 - Gal Costa - Relance.flac
      test-files/2e88a0e4c2cbe7a0106e72a02fa6df5aa353dd57
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-06 - Gal Costa - Da Maior Importância.flac
      test-files/501ec2a2851ba80f1abbd1afb38a0df6e0803750
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-07 - Gal Costa - Passarinho.flac
      test-files/40aa584497647ce1cec102fb1ac8333b2bb74fc1
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-08 - Gal Costa - Pontos De Luz.flac
      test-files/23847c12ef5e4cd534c787fb94367396a6cb5e99
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/01-09 - Gal Costa - Desafinado.flac
      test-files/f915353f212376771f2091984bbc3a511bdf377e
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/cover.jpeg
      test-files/8b69349c3404766aafc485a690f1b76514f282e6
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/India.cue
      test-files/b655ab775e823cff2af608b96cbb93fdd2a57c6e
    Gal Costa - India (2017) {MRBCD149} [CD FLAC]/India.log
      test-files/308656c4fde135c5189a1271d7368deeb844caed
test-torrents/e8903b0204b6e1bae4020298dfbcc35f16778e3e.torrent
  (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]
  complete solely based on sizes
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/12 - (Brother) Stop The Fussing & Fighting.flac
      test-files/52c9b93951b4ad6523fdce5c2db1d6500ceab60d
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/07 - Rain From The Sky (Rolling Down).flac
      test-files/cdb27d177bc8579029b1c9fbb4c4ac628eed315a
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/13 - Breaking Down The Barriers.flac
      test-files/a47963c82a67e172d6bc30038f85293d452b7f26
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/09 - Children Of Israel.flac
      test-files/d18c3227684c5fc0138fe5329727a870966bb04d
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/08 - Boasting.flac
      test-files/235011aa28aeac9bcbb2271bbff1ec4cb6dfde14
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/11 - By The Foot Of The Mountain.flac
      test-files/fd60c634c3733674135187563eb700c472672696
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/02 - Emanuel.flac
      test-files/fd5c3a6adaf8a8621256587488d435215e31c93b
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/01 - Wolf & Leopards.flac
      test-files/9212d51d4baff39c9aa6c715db631e49d68c5b0a
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/06 - Party Time.flac
      test-files/65159d34921320212b19b352537c008ee15d84ca
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/03 - Here I Come.flac
      test-files/78b13741b514f1ffe3fda1ebbb70b364b2c3ae36
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/05 - Created By The Father.flac
      test-files/3b6a90718be4b9075c37e0e9593f612213f3ad5e
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/04 - Whip Them Jah Jah.flac
      test-files/8a17a9b4a0fb0ec7655bfb0aa700eaefa5f18a25
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/10 - Lately Girl.flac
      test-files/241ff257ac30b745584dc3477cd2bff74d075c70
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Covers/Booklet 02.jpg
      test-files/a988573bcd1f95955dd16b8515b6222af62072fa
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Covers/Booklet 01.jpg
      test-files/22e5858615c3356ddaad40e7365546c134a08ba5
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Covers/Back.jpg
      test-files/12475508401d44454a57982420fbeb7100595179
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Covers/Front.jpg
      test-files/c42ba07755ccc15b6a7a736faf634aa4e87787c6
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Dennis Brown - Wolf & Leopards.log
      test-files/df99795e9da063974b0c18e767c8808658c25264
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Wolf & Leopards.cue
      test-files/02c77aec1ecef30cd622847b1d04b58d8441ad31
    (1977) Wolf & Leopards (2006 - VP Records ‎- VPCD2333-2) [FLAC]/Dennis Brown - Wolf & Leopards.m3u
      test-files/6e4c3e951806c5759e2696abcb33609a9560c5bc
test-torrents/29902e995af1905c763f9e2798099e58c6c72a73.torrent
  Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]
  complete solely based on sizes
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/01 Gas - Untitled.flac
      test-files/1f77d2058f10f52471b96939284009f2fdbda1a7
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/02 Gas - Untitled.flac
      test-files/f5ef9edd293f310957424d3644ff49fb4c1aaca1
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/03 Gas - Untitled.flac
      test-files/d62771b8c26d0a81a751864f33cead85118759f3
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/04 Gas - Untitled.flac
      test-files/11edaf862ca5a93daee1eb3671fe0faf888c8345
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/05 Gas - Untitled.flac
      test-files/e0a1e6c28a0d28094ec127061f8f6dc3bc79c3a4
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/06 Gas - Untitled.flac
      test-files/418015ec391e50d6ad2b94d97a8293f7c4976729
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/07 Gas - Untitled.flac
      test-files/0aff0426fbf2281c2a5ecd70a0175365930f5fff
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/Gas - Zauberberg.jpg
      test-files/9b768302f0d4f81cd275a61343c1d7d386f09033
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/Gas - Zauberberg.log
      test-files/fab62534b44ebf99d6654ae5ce792aedff0e7597
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/Gas - Zauberberg.m3u
      test-files/8b8b5e8ca3ee9c18b6f04ccea11c5220a3d02098
    Gas - Zauberberg (1997) {Mille Plateaux MP CD 45} [CD FLAC]/Zauberberg.cue
      test-files/ea24ef25cf2ef4ed95ba7273a15a1ce07430316f
test-torrents/0a5301abbcb78eafe4759c18e1680b0c3fc6d88f.torrent
  Amanaz - Africa [1975] [Album]
  complete solely based on sizes
    Amanaz - Africa [1975] [Album]/03 Sunday Morning.flac
      test-files/659b9136363e03b79dcf2c36524e78e3c1f77ac2
    Amanaz - Africa [1975] [Album]/02 I Am Very Far.flac
      test-files/01e4863b2263378588db295513d847546059d78f
    Amanaz - Africa [1975] [Album]/01 Amanaz.flac
      test-files/2c901dd5ef784d35971a53658dd47e4cb95ca3e7
    Amanaz - Africa [1975] [Album]/04 Khala My Friend.flac
      test-files/1a17ff021d9b2722a5ab334d160434ab519c1c25
    Amanaz - Africa [1975] [Album]/05 History of Man.flac
      test-files/fb12e17885c7a0e51faeb12ac48421efe2de2873
    Amanaz - Africa [1975] [Album]/06 Nsunka Lwendo.flac
      test-files/dcac2b2993dfbd021374fd661f1ec18e5027d3e0
    Amanaz - Africa [1975] [Album]/07 Africa.flac
      test-files/2c65a88f34280a423a8acc51154bf90500c5869f
    Amanaz - Africa [1975] [Album]/08 Green Apple.flac
      test-files/183ca8d21594664ce4ac613b051fcbc592363fd8
    Amanaz - Africa [1975] [Album]/09 Making the Scene.flac
      test-files/72540d206549dfa725cf342a5f111a17e9713868
    Amanaz - Africa [1975] [Album]/10 Easy Street.flac
      test-files/00accf254fccc6e06fad77dbe321fb8222c9666f
    Amanaz - Africa [1975] [Album]/11 Big Enough.flac
      test-files/5bf099ea81b8db5d45e7045d6c9391f196b8af1c
    Amanaz - Africa [1975] [Album]/12 Kale.flac
      test-files/af1d772d52a30f3f5a75aa5d99b082092c6d7dc9
    Amanaz - Africa [1975] [Album]/Africa.cue
      test-files/4237924af3568dcb5319f3cb6ce149c9e7308098
    Amanaz - Africa [1975] [Album]/Amanaz - Africa.log
      test-files/26ead2c24cdecfe0b5bc1c33f95c3c57b79035a3
    Amanaz - Africa [1975] [Album]/Amanaz - Africa.m3u
      test-files/183358aff106137bd15be3039149ccd5b888fe5f
test-torrents/f7927657797aed8c21ca74e35857ca05a5f62436.torrent
  2008 - Over All of Spain the Sky is Clear [WEB FLAC]
  complete solely based on sizes
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/cover.jpg
      test-files/8869f115f32cdf6db0759d470fbb4489713b38d2
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 01 Kivumu.flac
      test-files/7d7442c2c5d2eadfa92612e7bee761dd72d0529a
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 02 The Life and Death of Anne Zimmerman.flac
      test-files/c5ddbb6d61671c31a4bccec188a65b53a16f6201
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 03 Mansfield, Louisiana.flac
      test-files/dd7e3856c9c61397a50150c1c2402bb8307de86d
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 04 Gran Canaria.flac
      test-files/68115e755850d901ebed9ba99f400527cc8d360c
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 05 6EQUJ5.flac
      test-files/4f6a28721e6236bad18e229d879afa4014ea6ffe
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 06 St. Bernard.flac
      test-files/8d09baaa86529d4139265252deddee84c35f7e2f
    2008 - Over All of Spain the Sky is Clear [WEB FLAC]/Interbellum - Over All of Spain the Sky is Clear - 07 Moitessier Turns Back.flac
      test-files/a6732bd895e08b4e7297740ecf82def7d7786530
test-torrents/f72224df7da328831408d85e45c17f088458022e.torrent
  C.O.B. - Spirit of Love (2001) [FLAC]
  complete solely based on sizes
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/booklet01.jpg
      test-files/7e9f352425e322b9c3ad278eacf48783d4911fe4
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/booklet02.jpg
      test-files/268c1ccbcc6643fe98a2c83e6e4c6915f24d8a5b
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/booklet03.jpg
      test-files/60f4f0a83ccb33c8bdf91183e5a35a0b995a24ff
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/booklet04.jpg
      test-files/e8fa060cc3703e69e2bd3157869e362e04f2c09f
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/booklet05.jpg
      test-files/43f2982b89277943e8296d053e4163304675c69e
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/cdback.jpg
      test-files/8effaac3de40e4f53d9866bfbd35808cb057bb3e
    C.O.B. - Spirit of Love (2001) [FLAC]/Artwork/cdinside.jpg
      test-files/cc8164e4081ea4228b1963e384e9dfa9d7bc0a23
    C.O.B. - Spirit of Love (2001) [FLAC]/01 - Spirit of Love.flac
      test-files/f29c9111f9af6c2789eac493af15b20621e79f85
    C.O.B. - Spirit of Love (2001) [FLAC]/02 - Music of the Ages.flac
      test-files/69a002b0550173adbc23eaf05fc3f1dbc32e0c54
    C.O.B. - Spirit of Love (2001) [FLAC]/03 - Soft Touches of Love.flac
      test-files/c3fb72100420dd165dd1744a6f9b12a46dea7785
    C.O.B. - Spirit of Love (2001) [FLAC]/04 - Banjo Land.flac
      test-files/c8e3372f2e59218c1ba51e94f1f89d0a19a4c24a
    C.O.B. - Spirit of Love (2001) [FLAC]/05 - Wade in the Water.flac
      test-files/b0a5eec5dfb25b4238430a1d9a04a2ef43446270
    C.O.B. - Spirit of Love (2001) [FLAC]/06 - Scranky Black Farmer.flac
      test-files/41f667cbb73178c408a1535ab25f8f4b0482e3e0
    C.O.B. - Spirit of Love (2001) [FLAC]/07 - Evening Air.flac
      test-files/8a3b218554a9f6505a03a0e055adb8ceec0d5095
    C.O.B. - Spirit of Love (2001) [FLAC]/08 - Serpent's Kiss.flac
      test-files/e30ba30a39aaf4f625e0b06955e95453de1cd100
    C.O.B. - Spirit of Love (2001) [FLAC]/09 - Sweet Slavery.flac
      test-files/3df22034735a4691c40b1b227e40069e26f7ebd6
    C.O.B. - Spirit of Love (2001) [FLAC]/10 - When He Came Home.flac
      test-files/2ede616f08a101dafa629824447482e98e37c05b
    C.O.B. - Spirit of Love (2001) [FLAC]/C.O.B. - Spirit of Love.jpg
      test-files/a539139b4c358b979e45fb315d30cea07625b81b
    C.O.B. - Spirit of Love (2001) [FLAC]/C.O.B. - Spirit of Love.log
      test-files/6e4912e000b346121effcf156c5a663d353b7218
    C.O.B. - Spirit of Love (2001) [FLAC]/C.O.B. - Spirit of Love.m3u
      test-files/5b4cc2a15f1690ebe8ae50e246b05fdcf5dfe12d
    C.O.B. - Spirit of Love (2001) [FLAC]/Spirit of Love.cue
      test-files/c1703c417635e1c9e835b3de84d74425b0524f03
test-torrents/9dc89550099cb7411b373dffe391822a6a8ccbe3.torrent
  Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]
  2 candidates for Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/Kraftwerk - Autobahn.accurip
    test-files/edd9fd8d25c4baf1b47fa1ffd324046ea5e8ce64
    test-files/060faccc38f1e4a318772935bb2c0185db088a16
  picking hashmap test-files/edd9fd8d25c4baf1b47fa1ffd324046ea5e8ce64
  removing duplicate candidates 2 -> 1
  2 candidates for Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/Kraftwerk - Autobahn.cue
    test-files/457a9204e2d2a8c3ffcffb65c399b351eb930b28
    test-files/af164de1ff854539ad390129b9235c2f6019d9c9
  picking hashmap test-files/457a9204e2d2a8c3ffcffb65c399b351eb930b28
  removing duplicate candidates 2 -> 1
  2 candidates for Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/Kraftwerk - Die Mensch-Maschine.cue
    test-files/edd9fd8d25c4baf1b47fa1ffd324046ea5e8ce64
    test-files/060faccc38f1e4a318772935bb2c0185db088a16
  picking hashmap test-files/060faccc38f1e4a318772935bb2c0185db088a16
  removing duplicate candidates 2 -> 1
  2 candidates for Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/foo_dr.txt
    test-files/457a9204e2d2a8c3ffcffb65c399b351eb930b28
    test-files/af164de1ff854539ad390129b9235c2f6019d9c9
  picking hashmap test-files/af164de1ff854539ad390129b9235c2f6019d9c9
  removing duplicate candidates 2 -> 1
  complete after removing duplicates (1 MB)
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/01 Autobahn.flac
      test-files/a75b7f6a0e40d402919a0b45d5b36799a507a77f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/folder.jpg
      test-files/c098a8f11319d53301a577c962e51119d83129d3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/02 Kometenmelodie 1.flac
      test-files/2d6f87f378b87ddb5f38e0802b3deef8dc512509
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/03 Kometenmelodie 2.flac
      test-files/c2a0441f5a89cc53022d6462a3e624610619318f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/04 Mitternacht.flac
      test-files/fea23a1a06514b995c6dd1bcaec85725c78c3230
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/05 Morgenspaziergang.flac
      test-files/034264e62d379126a460e33a13e609498771d1d2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/folder.jpg
      test-files/b5a380b6e9f73bc06cfff7da03c24943e3d85ac8
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/foo_dr.txt
      test-files/db4ff5c5fc4866ac587e26506bf122175a6ebc0c
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/Kraftwerk - Autobahn.accurip
      test-files/edd9fd8d25c4baf1b47fa1ffd324046ea5e8ce64
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/Kraftwerk - Autobahn.cue
      test-files/457a9204e2d2a8c3ffcffb65c399b351eb930b28
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/Kraftwerk - Autobahn.log
      test-files/1d22eebd6def9bcf83d9e8dab1e5137f651ec7c7
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/artwork/cd.jpg
      test-files/5c99be9b8608653c3d2687c191493d1f614e9951
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/artwork/inner sleeve back.jpg
      test-files/f8ff6e35bf1279cd1e3d0980fae80ba7cef5431b
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/artwork/inner sleeve front.jpg
      test-files/f41c18b3f2fdb49d4fb65f46f2fe8d7f01511338
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/artwork/outer sleeve  front.jpg
      test-files/96807c193c1a602cd4d5c64250bea590a923e7e3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/01 Autobahn/artwork/outer sleeve back.jpg
      test-files/dc07a725653322f31976ba87569c44cdce812b77
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/01 Geigerzähler.flac
      test-files/9ca6b3fe742e10f7f579f5da5f7c61e6cb0028b3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/02 Radioaktivität.flac
      test-files/7ae6492d0f9cecd737177c714753b3db1c906648
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/03 Radioland.flac
      test-files/752a170f525b47fc11d9d5cc3b0c1dbc136190f6
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/04 Ätherwellen.flac
      test-files/5ddf6b8d82134a25282765b74c508c5803f9ba49
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/05 Sendepause.flac
      test-files/b8cb29a8eed1485522682f62304e8b10bc1da3d3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/06 Nachrichten.flac
      test-files/1b46d7a33cd2536c2aad4870c705c2e8292de057
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/07 Die Stimme der Energie.flac
      test-files/3312df9f01ce27a323f201ddf660ffacda339aa9
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/08 Antenne.flac
      test-files/be3d1127ed7fe785fe3d96b83cceef5922d04d77
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/09 Radio Sterne.flac
      test-files/bcfde3ec8c8eb78bac2d097efea3f84dd7cd3d38
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/10 Uran.flac
      test-files/08646e768823e644c105a2ec43ab9080f6b4a5e2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/11 Transistor.flac
      test-files/16911b0d30233b9b9c5256d5d84a0aa90e44fd71
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/12 Ohm Sweet Ohm.flac
      test-files/9dc4f8ba3c045ad82b4ece0af8ede5d1860a6080
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/folder.jpg
      test-files/5ade4462ce592003838c9463a25152ce8ecd0070
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/foo_dr.txt
      test-files/fe7ee9cfed8d48744551441d145916a7e99dbb35
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/Kraftwerk - Radio-Aktivität.accurip
      test-files/cd3ce4515db84a60eb3acd42635426255a009815
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/Kraftwerk - Radio-Aktivität.cue
      test-files/d9c88582e9811fb77c329aa9ae15014350af25cd
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/Kraftwerk - Radio-Aktivität.log
      test-files/b55da061d5864345eb2e73569ca5ce083b9b552a
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/artwork/back.jpg
      test-files/cc42a7d7421dccc2387c79a6d4731b27130a9c8a
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/artwork/cd.jpg
      test-files/0496b1e134715c200f8da7eeca57706fbc2fa166
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/artwork/front.jpg
      test-files/ab079e3079e338352cb7d0bc0d1434f132f890b7
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/artwork/sleeve back.jpg
      test-files/0cbab5727d324001c4c1b7298f6f8cf6a190b0f4
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/02 Radio-Aktivität/artwork/sleeve front.jpg
      test-files/5a62d3d7e763e91dce30831281393fba51dae421
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/01 Europa Endlos.flac
      test-files/4dfde5fcc32588756dd1fcd8bc63e0df73fd7e10
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/02 Spiegelsaal.flac
      test-files/a6d00d1f9cadf497592a9595f89980ece03032f3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/03 Schaufensterpuppen.flac
      test-files/50278dfc1a3f6bf7ed8da239dc47359fc61d32b2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/04 Trans Europa Express.flac
      test-files/0e65771d00a97c431fcfe9961c5c68ad8bcf3edb
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/05 Metall auf Metall.flac
      test-files/0dfbb2b65b528e6662c79250d7366b3adf73365f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/06 Abzug.flac
      test-files/28724203e93a3e01a190e50dd7ea91eeec21e612
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/07 Franz Schubert.flac
      test-files/d5dd10d53846d75686dbbfbca6932b35f459d99f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/08 Endlos Endlos.flac
      test-files/b2d5b61b94f3071620e6caa1212b6cc8f643da5e
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/folder.jpg
      test-files/6bfbd8f1ba5efc3b094ade776531b4936e106d2d
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/foo_dr.txt
      test-files/2eb027469ac99e84abcc8365e64fb73957e629a0
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/Kraftwerk - Trans Europa Express.accurip
      test-files/22cc80ad0de314b568eb2feadb377a1d4ee38083
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/Kraftwerk - Trans Europa Express.cue
      test-files/8f618365c3ea6d0099a97648e779902cbbccce97
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/Kraftwerk - Trans Europa Express.log
      test-files/fa86ab587d68431f90e3cafa2a422e15a677d157
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/artwork/cd.jpg
      test-files/e0e5ef62f35c85282d5f27196353d76fed7ebe17
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/artwork/inner sleeve back.jpg
      test-files/2d3f67fcbabcbca07b9461bbc71f81ea548e1997
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/artwork/inner sleeve front.jpg
      test-files/523a1091b76959b714f22050535379138dd61fb4
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/artwork/outer sleeve  front.jpg
      test-files/23ea9d1c09710957257ef2a4a124c0260a313406
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/03 Trans Europa Express/artwork/outer sleeve back.jpg
      test-files/82ccc3df08aabd3373aac6c386568469f29281f9
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/01 Die Roboter.flac
      test-files/ed3ad60167378c87c0f5797d4c4a8ea5d4ea7ca3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/02 Spacelab.flac
      test-files/4e5222affdbb636c50d45160c8c4b15af8852c5c
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/03 Metropolis.flac
      test-files/9eedbd3863a24801cd1902631241364a152e8c76
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/04 Das Model.flac
      test-files/45e0dbd9656dafdcd88462469b27d272a3c11b53
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/05 Neonlicht.flac
      test-files/354c9c947862d35c327784810c91bd18be740a7b
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/06 Die Mensch-Maschine.flac
      test-files/9538a94346f98aed91eb72e0413ae742fd0ffccb
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/folder.jpg
      test-files/566ac5312d17740edeef7098913091a72900b1ef
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/foo_dr.txt
      test-files/a1c43274755c917327d7513d2c00a4d094858c30
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/Kraftwerk - Die Mensch-Maschine.accurip
      test-files/f1453bb60c5e27df715e358881c91186e86a4ab6
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/Kraftwerk - Die Mensch-Maschine.cue
      test-files/060faccc38f1e4a318772935bb2c0185db088a16
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/Kraftwerk - Die Mensch-Maschine.log
      test-files/7c43cfff0c71456c85395897e80b6ca45afa0cdb
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/artwork/cd.jpg
      test-files/f2c46525b1c24f4b00d4659cc0c7ef2f57e6f863
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/artwork/inner sleeve back.jpg
      test-files/e21d118085246cea1223e7b49dcba3c095b791ae
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/artwork/inner sleeve front.jpg
      test-files/88ff0c7b0bc1eb61fa3c572c35840d16197cdf1c
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/artwork/outer sleeve back.jpg
      test-files/c23478608577798228e812146fdcacb9d8947624
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/04 Die Mensch-Maschine/artwork/outer sleeve front.jpg
      test-files/a9f396d1730287dc6e069302eab8e1bf24adab67
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/01 Computerwelt.flac
      test-files/8a6bfebf253409f5cd548ee55eb7e2a81e438da1
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/02 Taschenrechner.flac
      test-files/5ca26a6bf9541b95c3303f81e8d1e43568e08c6a
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/03 Nummern.flac
      test-files/69dcd98852056cf1622bf5f55d948255959e0814
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/04 Computerwelt 2.flac
      test-files/5b646383afdb318e6e9e42891ed64b9c726f87db
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/05 Computerliebe.flac
      test-files/03bb3325c309ebf4f5a2a732ba9896c7368e32a2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/06 Heimcomputer.flac
      test-files/d89118e8f097bde0f8d21f4877712e2ff5654546
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/07 It's More Fun to Compute.flac
      test-files/d0dcb4048385d055a49b786ed5e20c242485710c
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/folder.jpg
      test-files/5c691992237cef400bf6fca2ee460103a7b42d95
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/foo_dr.txt
      test-files/b5020abd9345313d56f653a83aeaf1bb8e19692b
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/Kraftwerk - Computerwelt.accurip
      test-files/8085302af14065e97ec05caa18b7f30355bb7851
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/Kraftwerk - Computerwelt.cue
      test-files/4efbad485c9a4b9d4604c28a4bd6eacbe0aa7b99
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/Kraftwerk - Computerwelt.log
      test-files/c4f3074f33738b787e743639a28d06f3b2629a72
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/artwork/cd.jpg
      test-files/2b9bcc20e53704581158992e5fe49763ed1d3972
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/artwork/inner sleeve back.jpg
      test-files/ed3644a2171d0402a779257343a6baeb7c6e8cff
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/artwork/inner sleeve front.jpg
      test-files/07c6acf167bc86e99acfe0cded04f8c48554ce95
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/artwork/outer sleeve back.jpg
      test-files/1fe1819307b7aa12b7b02d9d32438a6a61ae4677
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/05 Computerwelt/artwork/outer sleeve front.jpg
      test-files/4f3eaa40faffc65a50124802b6c2f772e34e098f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/01 Boing Boom Tschak.flac
      test-files/a287cb1030d5e729c90931e6ee2565374794ea3e
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/02 Techno Pop.flac
      test-files/465824aacb84867db09a44501487eca88a8c7491
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/03 Musique Non Stop.flac
      test-files/26f1cd796f4589734556ddbee79d4f01b0a8e515
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/04 Der Telefon-Anruf.flac
      test-files/9f384bd41991bb3fa1e8567576f024fcfc5a1076
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/05 House Phone.flac
      test-files/07078f8813e3ed031a7f7092224405596b37973c
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/06 Sex Objekt.flac
      test-files/8ec09bb3b4e8bc4b4a84f8911d9e501ab12dd138
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/07 Electric Café.flac
      test-files/4d11f6b9c1e74fa5a15bb0d67fe475c9f033557a
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/Der Katalog - Techno Pop.accurip
      test-files/0498c59ceceed65e06f4cd55fb083024a20a3690
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/Der Katalog - Techno Pop.cue
      test-files/cb895cf6aafa06f9c9319e4971c009e41c896456
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/Der Katalog - Techno Pop.log
      test-files/2e8af82bccb70e71e8bcf7b560af92977f6d744b
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/folder.jpg
      test-files/2685d70d9cceee3792f4abc90cd7a0980699820e
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/foo_dr.txt
      test-files/af164de1ff854539ad390129b9235c2f6019d9c9
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/artwork/cd.jpg
      test-files/8915611ebf6066eabd02096e62829f66e2105cd2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/artwork/inner sleeve back.jpg
      test-files/8067d6d892cc638e8209bdf41cbbe1fac73ee0cc
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/artwork/inner sleeve front.jpg
      test-files/c9706ce43f94115741a01d5d4017988f8c1ae8b8
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/artwork/outer sleeve back.jpg
      test-files/9893f0b3fd4a89d433839bc8c99401109f7ed0bb
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/06 Techno Pop/artwork/outer sleeve front.jpg
      test-files/bc72b059fc1fc744c2758aa931d5fd67e0b97256
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/01 Die Roboter.flac
      test-files/74392d44569dc19827420ddad90b572ddb1384b8
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/02 Computerliebe.flac
      test-files/29744c6ec601a14b5d951eff552596d75ffb813d
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/03 Taschenrechner.flac
      test-files/5b3b23ff7577c5eabd6f6938afbcdbf2ed483cb5
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/04 Dentaku.flac
      test-files/8398c9020ffd220bef7fd3e6aad015c623ead897
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/05 Autobahn.flac
      test-files/e8c99d9153e3e5a179d7086c1d5cbf34291a983d
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/06 Radioaktivität.flac
      test-files/c900c0805373d1983ea5077e329f4a8d6e807aa1
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/07 Trans Europa Express.flac
      test-files/1adf0e7c31fcb4be6737c2498e119dfe9a48bd4b
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/08 Abzug.flac
      test-files/0a5aa8b06ff7c28c06a49343c510f0dfa30127b1
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/09 Metall auf Metall.flac
      test-files/a387abfd125e21f7d3563cca152cdc76315f14e5
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/10 Heimcomputer.flac
      test-files/a8294ccd19779232aa80c50d9b88b1734dac9a70
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/11 Musik Non Stop.flac
      test-files/0783e3d1ecf27070ca0a7c79e0b1f97b4eb54ae7
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/folder.jpg
      test-files/c68189ff4d4fd92d763ba2edfc96b754ef2518d1
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/foo_dr.txt
      test-files/950d1a9aba1893de1179ba5545fbb423d63176eb
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/Kraftwerk - The Mix.accurip
      test-files/a8eec5946c01c9d61014ff7163892b6500796e67
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/Kraftwerk - The Mix.cue
      test-files/c20e23aef7ab6e25973f8603470fb302b3de6bfd
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/Kraftwerk - The Mix.log
      test-files/a520d29aa71f5fe2300b15072b073b0c802e0a78
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/artwork/cd.jpg
      test-files/a8123aff744b40b726572f9beadca8a683268377
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/artwork/inner sleeve back.jpg
      test-files/db6ffe836e3ade13b4677f2e5d6017d2a79b46cd
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/artwork/inner sleeve front.jpg
      test-files/b757fdf5d914d4e44da5a6c33f553ea072bf17df
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/artwork/outer sleeve back.jpg
      test-files/a3be42b1eb953540de1c422fb9621a518288dff2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/07 The Mix/artwork/outer sleeve front.jpg
      test-files/94d0eb84f9782faf18d93bb343bd52be9fc524d6
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/01 Prologue.flac
      test-files/2f4ff6c366834266cd7005d68cec103dacac3fec
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/02 Tour de France Étape 1.flac
      test-files/f8dc4ad1ed2a0190f1b4b53c9ac65d0e205b6eae
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/03 Tour de France Étape 2.flac
      test-files/ab204ff74846b16ee69df6e9d38523e75d8874d3
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/04 Tour de France Étape 3.flac
      test-files/5b6fe4dc0e6a83f09d4cad68a8d8a7215afb0d67
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/05 Chrono.flac
      test-files/09ad50707a00da6e07a56b1958ecbd6ea8a3c613
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/06 Vitamin.flac
      test-files/7256c251ac55dd00c9cba07c4d00be813abbb85f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/07 Aéro Dynamik.flac
      test-files/f0114f053509a174378d07b6daea224ab36c83a1
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/08 Titanium.flac
      test-files/8d716c0d1bbca04021753e61bc3a2445c8f9df30
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/09 Elektro Kardiogramm.flac
      test-files/c7f2df56a72a76a3dedbe3e55130504766e42016
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/10 La Forme.flac
      test-files/5d89dd8eab27a82c956374c4746fa722d5c8ca18
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/11 Régéneration.flac
      test-files/c1258d0d724f1ba95bb9b699f8fb112516f9f4c0
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/12 Tour de France.flac
      test-files/41a7e4df2470a456c94dc7b42c4b90ebd4ace0fe
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/folder.jpg
      test-files/8a6cdfc7d886409b91b23a108332e4fc52314cf5
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/foo_dr.txt
      test-files/931b3c81b3f7b151c511d9b1a3cec975b8b76763
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/Kraftwerk - Tour de France.accurip
      test-files/4653a3bd78196639fa82dd85bb09347d57439ea2
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/Kraftwerk - Tour de France.cue
      test-files/24a86286e152025da3880a325053ff595e8ef2a9
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/Kraftwerk - Tour de France.log
      test-files/6f16cd7773f5176923e09815109411c1828d2d4f
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/artwork/cd.jpg
      test-files/ffbf310238368a1d9817c9aa3ada485c1a04512b
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/artwork/inner sleeve back.jpg
      test-files/dd3f46821de6cfbf5397f9a5b6165abaee51452d
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/artwork/inner sleeve front.jpg
      test-files/aaa099b8dbc73db12bdfeb11db69c9333d594f44
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/artwork/outer sleeve back.jpg
      test-files/659caf4bd4bb0ffa43eeb72bffa32b907d40002e
    Kraftwerk - Der Katalog (2004) {KLANGBOX 002DE CD 2009} [FLAC]/08 Tour de France/artwork/outer sleeve front.jpg
      test-files/30fdcd7a181fc3655ca991ef3068a04a6cd5bbe9
successfully completed 10 torrents
```
