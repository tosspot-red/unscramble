#!/usr/bin/env -S python3

import fastbencode, copy, getopt, hashlib, json, os, shutil, sys
from io import BytesIO
from itertools import product

debug = False
really = False
verify = False

def readTorrentPieces(fn):
    files = []
    with open(fn, 'rb') as f:
        metainfo = fastbencode.bdecode(f.read())
    info = metainfo[b'info']
    for file_info in info[b'files']:
        subs = []
        for p in file_info[b'path']:
            try:
                n = p.decode('utf-8')
            except:
                n = p.decode('latin-1')
            subs.append(n)
        try:
            n = info[b'name'].decode('utf-8')
        except:
            n = info[b'name'].decode('latin-1')
        subpath = '%s/%s' % (n, '/'.join(subs))
        files.append({'path':subpath, 'length':file_info[b'length']})
    pieces = []
    piecesBytes = BytesIO(info[b'pieces'])
    while True:
        piece = piecesBytes.read(20)
        if piece:
            pieces.append(piece)
        else:
            break
    return info[b'piece length'], files, pieces

def readBytes(fn, offset, length):
    with open(fn, 'rb') as f:
        f.seek(offset)
        b = f.read(length)
    return b

def checkDigest(b, digest):
    return hashlib.sha1(b).digest() == digest

def readTorrent(fn):
    length, files, pieces = readTorrentPieces(fn)
    r = []
    offset = 0
    pno = 0
    f = 0
    for p in pieces:
        r.append({'digest':p, 'chunks':[]})
        want = length
        while want > 0:
            if offset + want <= files[f]['length']:
                take = want
            else:
                take = files[f]['length'] - offset
            r[len(r) - 1]['chunks'].append({'offset':offset, 'length':take, 'file':f})
            offset += take
            if offset == files[f]['length']:
                offset = 0
                f += 1
                if f == len(files):
                    break
            want -= take
        pno += 1
    return files, r

count = 0
def findFiles(dn, files):
    global count
    for f in os.listdir(dn):
        if f == '@eaDir':
            continue
        fn = '%s/%s' % (dn, f)
        if os.path.isdir(fn):
            findFiles(fn, files)
        elif os.path.isfile(fn):
            size = str(os.path.getsize(fn))
            if size in files:
                files[size].append(fn)
            else:
                files[size] = [fn]
            count += 1
            if debug and count % 1000 == 0:
                print(' %d' % count)

def findTorrents(dn):
    r = []
    for f in os.listdir(dn):
        fn = '%s/%s' % (dn, f)
        if os.path.isdir(fn):
            r.extend(findTorrents(fn))
        elif os.path.isfile(fn) and f.lower().endswith('.torrent'):
            r.append(fn)
    return r

def isComplete(torrentFiles):
    for tf in torrentFiles:
        if len(tf['candidates']) != 1:
            return False
    return True

def verifyComplete(torrentFiles, digests):
    for d in digests:
        b = b''
        for c in d['chunks']:
            b += readBytes(torrentFiles[c['file']]['candidates'][0], c['offset'], c['length'])
        if not checkDigest(b, d['digest']):
            return False
    return True

def removeComplete(torrentFiles, files):
    for tf in torrentFiles:
        if len(tf['candidates']) == 1 and tf['candidates'][0] in files[str(tf['length'])]:
            files[str(tf['length'])].remove(tf['candidates'][0])
            if len(files[str(tf['length'])]) == 0:
                del files[str(tf['length'])]

def mkdir(fn):
    a = fn.split('/')
    for i in range(2, len(a)):
        dn = '/'.join(a[0:i])
        if os.path.isdir(dn):
            continue
        if really:
            os.mkdir(dn)

def moveComplete(t, torrentFiles, outdir):
    if really:
        shutil.move(t, '%s/%s' % (outdir, os.path.basename(t)))
    for tf in torrentFiles:
        mkdir('%s/%s' % (outdir, tf['path']))
        print('    %s' % tf['path'])
        print('      %s' % tf['candidates'][0])
        if os.access('%s/%s' % (outdir, tf['path']), os.R_OK):
            print('error: target "%s/%s" already exists' % (outdir, tf['path']))
        else:
            if really:
                shutil.move(tf['candidates'][0], '%s/%s' % (outdir, tf['path']))

cache = {}
def getCachedHash(file, size):
    global cache
    if file in cache:
        return cache[file]
    digest = hashlib.sha1(readBytes(file, 0, size)).digest()
    cache[file] = digest
    return digest

def removeDuplicates(torrentFiles, limit):
    usedUp = []
    for tf in torrentFiles:
        if len(tf['candidates']) > 1 and tf['length'] <= limit:
            hashmap = {}
            for f in tf['candidates']:
                if not f in usedUp:
                    k = getCachedHash(f, tf['length'])
                    if k in hashmap:
                        hashmap[k].append(f)
                    else:
                        hashmap[k] = [f]
            oldlen = len(tf['candidates'])
            tf['candidates'] = []
            picked = 0
            for k in hashmap.keys():
                if len(hashmap[k]) == 1:
                    tf['candidates'].append(hashmap[k][0])
                else:
                    if picked == 0:
                        if debug:
                            print('  picking hashmap %s' % hashmap[k][0])
                        tf['candidates'].append(hashmap[k][0])
                        usedUp.append(hashmap[k][0])
                        picked += 1
                    else:
                        tf['candidates'].extend(hashmap[k])
            if len(tf['candidates']) != oldlen:
                if debug:
                    print('  removing duplicate candidates %d -> %d' % (oldlen, len(tf['candidates'])))

def search(torrents, files, outdir):
    remaining = []
    for t in torrents:

        print(t)
        torrentFiles, digests = readTorrent(t)
        print('  %s' % torrentFiles[0]['path'].split('/')[0])
        skip = False
        for tf in torrentFiles:
            if not str(tf['length']) in files:
                print('  skipping due to no files of size %d' % tf['length'])
                skip = True
                break
            tf['candidates'] = copy.deepcopy(files[str(tf['length'])])
        if skip:
            continue
        if isComplete(torrentFiles):
            print('  complete solely based on sizes')
            if verify:
                print('    verifying complete torrent...', end='')
                sys.stdout.flush()
                if not verifyComplete(torrentFiles, digests):
                    print(' failed')
                    continue
                print(' successful')
            moveComplete(t, torrentFiles, outdir)
            removeComplete(torrentFiles, files)
            continue

        removeDuplicates(torrentFiles, 1024*1024)
        if isComplete(torrentFiles):
            print('  complete after removing duplicates (1 MB)')
            if verify:
                print('    verifying complete torrent...', end='')
                sys.stdout.flush()
                if not verifyComplete(torrentFiles, digests):
                    print(' failed')
                    continue
                print(' successful')
            moveComplete(t, torrentFiles, outdir)
            removeComplete(torrentFiles, files)
            continue

        print('  looking for digests with multiple candidates for only one file')
        if debug:
            print('    digests %s' % digests)
        while True:
            modified = False
            minProd, minCandidates, minDigest = (None, None, None)
            if debug:
                print('      looking for minimum')
            for d in digests:
                if debug:
                    print('        testing digest %s' % d)
                candidates = []
                factors = 0
                prod = 1
                for c in d['chunks']:
                    if debug:
                        print('          chunk %s' % c)
                        print('          file %d %s' % (c['file'], torrentFiles[c['file']]))
                    tf = torrentFiles[c['file']]
                    candidates.append(tf['candidates'])
                    prod *= len(tf['candidates'])
                    if len(tf['candidates']) > 0:
                        factors += 1
                if debug:
                    print('          factors %d, prod %d' % (factors, prod))
                if factors == 1 and prod > 1 and (minProd == None or minProd > prod):
                    minProd, minCandidates, minDigest = (prod, candidates, d)
            if minProd == None:
                if debug:
                    print('    minProd == None, break')
                break
            if debug:
                print('    minimum factor %d' % minProd)
                print('    for digest chunks %s' % minDigest['chunks'])
                for c in minDigest['chunks']:
                    print('      file %d %s' % (c['file'], torrentFiles[c['file']]))
                print('    with candidates %s' % minCandidates)
            if minProd > 1000:
                print('      too big! %.1E combinations' % minProd)
                break
            for comb in list(product(*minCandidates)):
                if len(comb) > len(set(comb)):
                    continue
                if debug:
                    print('      trying %s' % str(comb))
                nr = 0
                b = b''
                passMeansMatch = False
                for c in minDigest['chunks']:
                    if comb[nr] in minCandidates:
                        tf = torrentFiles[c['file']]
                        if c['offset'] == 0 and c['length'] == tf['length']:
                            passMeansMatch = True
                    b += readBytes(comb[nr], c['offset'], c['length'])
                    nr += 1
                if checkDigest(b, minDigest['digest']):
                    if passMeansMatch == True:
                        if debug:
                            print('        pass, means match')
                        nr = 0
                        for c in minDigest['chunks']:
                            tf = torrentFiles[c['file']]
                            if len(tf['candidates']) > 1:
                                tf['candidates'] = [comb[nr]]
                                if debug:
                                    print('          set candidate %s' % comb[nr])
                                modified = True
                                break
                            nr += 1
                    else:
                        if debug:
                            print('        pass')
                else:
                    if debug:
                        print('        fail, remove candidate')
                    nr = 0
                    for c in minDigest['chunks']:
                        tf = torrentFiles[c['file']]
                        if len(tf['candidates']) > 1:
                            tf['candidates'].remove(comb[nr])
                            if debug:
                                print('          removed candidate %s' % comb[nr])
                                print('            from tf %s' % tf)
                            modified = True
                            break
                        nr += 1
            if not modified:
                if debug:
                    print('    not modified, break')
                break
        if isComplete(torrentFiles):
            print('  complete after looking for digests with multiple candidate for only one file')
            if verify:
                print('    verifying complete torrent...', end='')
                sys.stdout.flush()
                if not verifyComplete(torrentFiles, digests):
                    print(' failed')
                    continue
                print(' successful')
            moveComplete(t, torrentFiles, outdir)
            removeComplete(torrentFiles, files)
            continue

        print('  looking for digests with few candidates')
        while True:
            modified = False
            todo = []
            for d in digests:
                candidates = []
                prod = 1
                for c in d['chunks']:
                    tf = torrentFiles[c['file']]
                    candidates.append(tf['candidates'])
                    prod *= len(tf['candidates'])
                if prod > 1:
                    todo.append((prod, candidates, d))
            todo = sorted(todo, key=lambda x: x[0])
            for do in todo:
                minProd, minCandidates, minDigest = do
                if debug:
                    print('    minimum product %d' % minProd)
                if minProd > 1000:
                    print('      too big! %.1E combinations' % minProd)
                    break
                passes = []
                for comb in list(product(*minCandidates)):
                    if len(comb) > len(set(comb)):
                        continue
                    if debug:
                        print('      trying %s' % str(comb))
                    nr = 0
                    b = b''
                    for c in minDigest['chunks']:
                        b += readBytes(comb[nr], c['offset'], c['length'])
                        nr += 1
                    if checkDigest(b, minDigest['digest']):
                        if debug:
                            print('      pass')
                        passes.append(comb)
                    else:
                        if debug:
                            print('      fail')
                if len(passes) == 1:
                    if debug:
                        print('        exactly one pass!')
                    comb = passes[0]
                    nr = 0
                    for c in minDigest['chunks']:
                        tf = torrentFiles[c['file']]
                        if len(tf['candidates']) > 1:
                            tf['candidates'] = [comb[nr]]
                            if debug:
                                print('          set candidate %s' % comb[nr])
                            modified = True
                        nr += 1
                else:
                    if debug:
                        print('        %d passes' % len(passes))
                if modified:
                    break
            if not modified:
                break
        if isComplete(torrentFiles):
            print('  complete after looking for digests with few candidates')
            if verify:
                print('    verifying complete torrent...', end='')
                sys.stdout.flush()
                if not verifyComplete(torrentFiles, digests):
                    print(' failed')
                    continue
                print(' successful')
            moveComplete(t, torrentFiles, outdir)
            removeComplete(torrentFiles, files)
            continue

        removeDuplicates(torrentFiles, 200*1024*1024)
        if isComplete(torrentFiles):
            print('  complete after removing duplicates (200 MB)')
            if verify:
                print('    verifying complete torrent...', end='')
                sys.stdout.flush()
                if not verifyComplete(torrentFiles, digests):
                    print(' failed')
                    continue
                print(' successful')
            moveComplete(t, torrentFiles, outdir)
            removeComplete(torrentFiles, files)
            continue

        print('  incomplete')
        if debug:
            for tf in torrentFiles:
                if len(tf['candidates']) > 1:
                    print(tf['candidates'])
        remaining.append(t)

    return remaining 

def usage():
    print('usage: %s [-d] [-R] torrents-dir files-dir output-dir' % sys.argv[0])
    exit(1)

def main():
    global debug, really, verify
    try:
        opts, args = getopt.getopt(sys.argv[1:], 'dRV')
    except getopt.GetoptError as err:
        print(err)
        usage()
        exit(1)
    for o, a in opts:
        if o == '-d':
            debug = True
        elif o == '-R':
            really = True
        elif o == '-V':
            verify = True
    if len(args) != 3:
        usage()
    torrentsDir = args[0]
    filesDir = args[1]
    outputDir = args[2]

    print('searching %s for torrents...' % torrentsDir)
    torrents = sorted(findTorrents(torrentsDir))
    print('found %d torrents' % len(torrents))

    print('searching %s for files...' % filesDir)
    files = {}
    findFiles(filesDir, files)
    print('found %d files' % len(files))

    while len(torrents) > 0:
        print('%d torrents remaining' % len(torrents))
        remaining = search(torrents, files, outputDir)
        if len(remaining) == len(torrents):
            print('giving up, %d torrents remaining' % len(remaining))
            break
        print('successfully completed %d torrents' % (len(torrents) - len(remaining)))
        torrents = remaining

if __name__ == '__main__':
    main()
