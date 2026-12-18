#!/usr/bin/env -S python3

import getopt, os, random, shutil, subprocess, sys

debug = False
testNumber = 0
onlyTest = None
fixedSeed = None

def create_torrent(fn, dn, ps):
    # piece size: >= 16 KB and power of two (16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192)
    res = subprocess.run(['/usr/bin/transmission-create', '-o', fn, '-s', str(ps), '-t', 'https://non.existant/', dn], capture_output=True)
    if res.returncode != 0 or not os.access(fn, os.R_OK):
        print(res)
        print('error: torrent not created %s' % fn)
        exit(1)

def run_unscramble():
    args = ['../unscramble.py', '-R', '-V', 'torrents', 'files', 'output']
    if debug:
        args.insert(1, '-d')
    res = subprocess.run(args, capture_output=True)
    if res.returncode != 0:
        print('returncode %d' % res.returncode)
        print(res.stdout.decode('utf-8'))
        print(res.stderr.decode('utf-8'))
        exit(1)
    if debug:
        print(res.stdout.decode('utf-8'))

def describe(dn):
    dirs = []
    files = []
    for f in sorted(os.listdir(dn)):
        fn = '%s/%s' % (dn, f)
        if os.path.isdir(fn):
            dirs.append('/'.join(fn.split('/')[1:]))
            subdirs, subfiles = describe(fn)
            dirs.extend(subdirs)
            files.extend(subfiles)
        elif os.path.isfile(fn):
            files.append('/'.join(fn.split('/')[1:]))
    return sorted(dirs), sorted(files)

def expect(dn, dirs, files):
    d, f = describe(dn)
    if d != dirs or f != files:
        print('expect %s failed:' % dn)
    if d != dirs:
        print('  dirs:  is        %s !=' % d)
        print('         should be %s' % dirs)
    if f != files:
        print('  files: is        %s !=' % f)
        print('         should be %s' % files)
    if d != dirs or f != files:
        exit(1)

def clearDir(d):
    if os.access(d, os.R_OK):
        shutil.rmtree(d)
    os.mkdir(d)

def clearDirs():
    clearDir('torrents')
    clearDir('files')
    clearDir('output')

def randStr(l):
    t = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    s = ''
    while len(s) < l:
        s += t[random.randint(0, len(t)-1)]
    return s

def randomSimilarWriter(f, size, n=0):
    t = b'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    i = random.randint(0, len(t)-1)
    j = random.randint(0, size-1)
    s = t[i:i+1]*j + b'-' + t[i:i+1]*(size-j-1)
    f.write(s)

def randomGroupWriter(f, size, n=0):
    t = [120, 640, 1200, 2700, 65123, 129876, 2345678, 34567890]
    size = t[random.randint(0, len(t)-1)]
    f.write(random.randbytes(random.randint(1, size)))

def randomSizeWriter(f, size, n=0):
    f.write(random.randbytes(random.randint(1, size)))

def randomContentWriter(f, size, n=0):
    f.write(random.randbytes(size))

def constWriter(f, size, n=0):
    f.write(b'A'*size)

def staticWriter(f, size, n=0):
    t = b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789'
    i = n % len(t)
    f.write(t[i:i+1]*size)

def modifierAddSurplusOneByteDiffers(preFiles, noFiles=1, noPerFile=1):
    badFiles = []
    # pick noFiles unique files
    if noFiles > len(preFiles):
        noFiles = len(preFiles)
    ofs = []
    while len(ofs) < noFiles:
        of = preFiles[random.randint(0, len(preFiles)-1)]
        if not of in ofs:
            ofs.append(of)
    # for each original file, produce 40 surplus files
    j = 0
    for of in ofs:
        j += 1
        size = os.path.getsize(of)
        with open(of, 'rb') as f:
            s = f.read()
        for i in range(0, noPerFile):
            nf = '%s-surplus%d' % (of, i)
            r = random.randint(0, size-2)
            # must differ by one byte, cannot be equal!
            t = s[0:r] + bytes([(s[r] + j) % 256]) + s[r+1:]
            with open(nf, 'wb') as f:
                f.write(t)
            badFiles.append(nf)
    return badFiles

def modifierAddSurplus(preFiles, noFiles=1):
    badFiles = []
    for i in range(0, noFiles):
        of = preFiles[random.randint(0, len(preFiles)-1)]
        size = os.path.getsize(of)
        nf = '%s-surplus%d' % (of, i)
        with open(nf, 'wb') as f:
            randomContentWriter(f, size)
        badFiles.append(nf)
    return badFiles

def torrentsByFiles(torrents, files, fileSize, pieceSize, writer, seed=None, modifier=None, modifierArgs={}):
    global testNumber, onlyTest, fixedSeed
    testNumber += 1
    if onlyTest != None and testNumber != onlyTest:
        return
    if fixedSeed != None:
        seed = fixedSeed
    if seed == None:
        seed = random.randint(0, 2**32-1)
    random.seed(seed)
    print('test %d: torrentsByFiles: %d torrents, %d files, filesize %d, pieceSize %d, %s, seed %d' % (testNumber, torrents, files, fileSize, pieceSize, writer.__name__, seed))
    clearDirs()
    expectFiles = []
    expectDirs = []
    preFiles = []
    for j in range(1, torrents+1):
        dn = 'files/%2.2d' % j
        os.mkdir(dn)
        for i in range(1, files+1):
            expectFiles.append('%2.2d/%2.2d' % (j, i))
            fn = '%s/%2.2d' % (dn, i)
            with open(fn, 'wb') as f:
                writer(f, fileSize, n=(j-1)*files+i-1)
        create_torrent('torrents/%2.2d.torrent' % j, dn, pieceSize)
        expectDirs.append('%2.2d' % j)
        expectFiles.append('%2.2d.torrent' % j)
    for j in range(1, torrents+1):
        for i in range(1, files+1):
            fn = 'files/%2.2d/%s-%2.2d' % (j, randStr(3), i)
            shutil.move('files/%2.2d/%2.2d' % (j, i), fn)
            preFiles.append(fn)
    expectFiles = sorted(expectFiles)
    preFiles = sorted(preFiles)
    expectBadFiles = []
    if modifier != None:
        print('  running modifier %s args %s' % (modifier.__name__, modifierArgs))
        expectBadFiles = modifier(preFiles, **modifierArgs)
    expectBadFiles = sorted(list(map(lambda s: s.replace('files/', ''), expectBadFiles)))
    run_unscramble()
    expect('torrents', [], [])
    expect('files', expectDirs, expectBadFiles)
    expect('output', expectDirs, expectFiles)

def tenByTen(fileSize, pieceSize, writer):
    torrentsByFiles(10, 10, fileSize, pieceSize, writer)

def usage():
    print('usage: %s [-d] [-n test] [-s seed] [--clobber]' % sys.argv[0])
    print('\t-d\trun unscramble.py with -d and show its output (default: off)')
    print('\t-n test\tonly run the test with the specified number (default: run all tests)')
    print('\t-s seed\tuse the specified seed number (default: use a random seed)')
    exit(2)

def main():
    global debug, onlyTest, fixedSeed
    clobber = False
    try:
        opts, args = getopt.getopt(sys.argv[1:], 'dn:s:', ['clobber'])
    except getopt.GetoptError as err:
        print(err)
        usage()
    for o, a in opts:
        if o == '-d':
            debug = True
        elif o == '--clobber':
            clobber = True
        elif o == '-n':
            onlyTest = int(a)
        elif o == '-s':
            fixedSeed = int(a)

    if (not clobber) and (os.access('torrents', os.R_OK) or os.access('files', os.R_OK) or os.access('output', os.R_OK)):
        print('existing directories "torrents", "files", and "output" in the current directory will be destroyed by the tests.')
        print('run with argument --clobber to ignore this warning')
        exit(1)

    # fails: 116280 solutions, drop
    #torrentsByFiles(2, 10,         1, 64, staticWriter)
    # fails: 30240 solutions, drop
    #torrentsByFiles(2, 5,         1, 64, staticWriter)

    # trivial fast case first:
    torrentsByFiles(1, 1, 1024, 64, randomSizeWriter)

    # larger but still trivial cases:
    torrentsByFiles(1, 10, 64*1024, 256, randomSizeWriter)
    torrentsByFiles(10, 10, 64*1024, 256, randomSizeWriter)
    torrentsByFiles(20, 20, 256*1024, 256, randomSizeWriter)

    # one piece overlaps two files, with multiple candidates
    torrentsByFiles(20, 2, 63*1024, 64, randomContentWriter)

    # file sizes close/equal to piece size or otherwise peculiar
    torrentsByFiles(2,  3,         1, 64, staticWriter)
    torrentsByFiles(2, 10, 64*1024-1, 64, randomContentWriter)
    torrentsByFiles(2, 10, 64*1024  , 64, randomContentWriter)
    torrentsByFiles(2, 10, 64*1024+1, 64, randomContentWriter)

    # total data ending precisely in final piece or off by one
    torrentsByFiles( 2, 4,  64*1024  , 256, randomContentWriter)
    torrentsByFiles(10, 1, 256*1024-1, 256, randomContentWriter)
    torrentsByFiles(10, 1, 256*1024  , 256, randomContentWriter)
    torrentsByFiles(10, 1, 256*1024+1, 256, randomContentWriter)

    # all files are equal size and have random content (i.e. differ completely)
    torrentsByFiles(1, 10, 256*1024, 64, randomContentWriter)
    torrentsByFiles(10, 10, 256*1024, 128, randomContentWriter)
    torrentsByFiles(10, 10, 1024*1024+1, 512, randomContentWriter)
    torrentsByFiles(10, 10, 2*1024*1024, 512, randomContentWriter)

    # all files are equal size but have slight content difference, tests whole-file hashing if <1MB, <200MB
    torrentsByFiles(1, 10, 256*1024, 64, randomSimilarWriter)
    torrentsByFiles(10, 10, 256*1024, 128, randomSimilarWriter)
    # similar, but >1MB, <200MB
    torrentsByFiles(1, 10, 8*1024*1024, 256, randomSimilarWriter)
    # similar, but >200MB
    torrentsByFiles(1, 3, 201*1024*1024, 8192, randomSimilarWriter)

    # all files are equal size and fit into a single block
    #   different sizes are fast
    torrentsByFiles(1, 3, 1024*1024, 4096, randomSizeWriter)
    torrentsByFiles(1, 3, 1024*1024, 4096, randomContentWriter)
    #   same content must hash all combinations
    #     repeated content in the same torrent
    torrentsByFiles(1, 3, 1024*1024, 4096, constWriter)
    #     repeated content across different torrents
    torrentsByFiles(3, 1, 1024*1024, 4096, constWriter)

    # files with sizes in groups (first trivial for comparison)
    torrentsByFiles(10, 10, 100*1024, 512, randomSizeWriter)
    torrentsByFiles(10, 10, 100*1024, 512, randomGroupWriter)

    # add surplus files ("decoys")
    #   same size conflicts, but random content
    torrentsByFiles(1, 20, 256*1024, 256, writer=randomSizeWriter, modifier=modifierAddSurplus, modifierArgs={'noFiles':20})
    #   copies of the same size, but with one byte altered
    torrentsByFiles(2, 20, 256*1024, 256, writer=randomSizeWriter, modifier=modifierAddSurplusOneByteDiffers, modifierArgs={'noFiles':2, 'noPerFile':5})
    # a unique match among many decoys
    #  differences in same piece
    torrentsByFiles(1, 1, 256*1024, 256, writer=randomContentWriter, modifier=modifierAddSurplusOneByteDiffers, modifierArgs={'noFiles':1, 'noPerFile':128})
    #  difference across multiple pieces
    torrentsByFiles(1, 1, 256*1024,  64, writer=randomContentWriter, modifier=modifierAddSurplusOneByteDiffers, modifierArgs={'noFiles':1, 'noPerFile':128})

    # unsolvable: 100 files of 1K each, all different, all fit into one piece -> 100^10 = 1.0E20
    #tenByTen(1024, 512)
    #tenByTen(1024, 16)
    #tenByTen(2048, 16) # 1.0E16
    #tenByTen(4096, 16) # 1.0E8

    #for fs in [20000, 500000]:
    #    for ps in [64, 128, 256, 512, 1024, 2048, 4096, 8192]:
    #        #tenByTen(fs, ps, randomContentWriter)
    #        tenByTen(fs, ps, randomSizeWriter)
    #        tenByTen(fs, ps, staticWriter)

    #tenByTen(1024*1024, 512, randomContentWriter)
    #tenByTen(8192, 16, randomContentWriter)

if __name__ == '__main__':
    main()

