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
python unscramble.py torrents-dir files-dir output-dir
```

This will read all .torrent files from torrents-dir and scan all files in files-dir.
It will iterate over all .torrent files and print what files it found and what their proper folder and file names are.
It won't actually modify (rename, move) anything.

Once you've verified the results, run
```
python -R unscramble.py torrents-dir files-dir output-dir
```

This will move all completely identified files to output-dir, with proper folder and file names, such
that they can be added to a BitTorrent client. Unidentified files are left unmodified where they are.

## How it works

A .torrent file contains (among other things)
- a folder name
- a list of files with
  - file name (including sub-folder names)
  - exact file size
- a list of pieces, which are hashes over sections of files

The most simple strategy to find all files associated with a torrent is to search for files of exactly the right sizes.
If there is exactly one set of files that perfect matches the right sizes, that's a quick win.

When there are multiple files of the same size, the piece hashes are used, but there is a complication:
We don't have a hash over each entire file. Instead, one hash can cover one or more sections from different files.
So, we first calculate which files' sections are part of each piece. Then, for each file, assemble all possible candidates with exactly
the right file size.
Then iterate over all possible combinations, read the candidates' sections, and compare the resulting hash with the expected value from the piece.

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
