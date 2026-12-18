#!/usr/bin/env -S python3

import copy, getopt, hashlib, os, shutil, sys
from io import BytesIO

debug = False
really = False
verify = False

# from https://github.com/wally-crunk/wimp/blob/main/wimp.py
def bdecode(data: bytes) -> Any:
    def _decode(idx: int) -> Tuple[Any, int]:
        if idx >= len(data):
            raise BencodeError("Unexpected end of data")
        c = data[idx:idx + 1]
        if c == b"i":
            end = data.find(b"e", idx)
            if end == -1:
                raise BencodeError("Unterminated integer")
            try:
                num = int(data[idx + 1:end])
            except ValueError as exc:
                raise BencodeError("Invalid integer") from exc
            return num, end + 1
        if c == b"l":
            items = []
            idx += 1
            while idx < len(data) and data[idx:idx + 1] != b"e":
                item, idx = _decode(idx)
                items.append(item)
            if idx >= len(data):
                raise BencodeError("Unterminated list")
            return items, idx + 1
        if c == b"d":
            items = []
            idx += 1
            while idx < len(data) and data[idx:idx + 1] != b"e":
                key, idx = _decode(idx)
                val, idx = _decode(idx)
                items.append((key, val))
            if idx >= len(data):
                raise BencodeError("Unterminated dict")
            return dict(items), idx + 1
        if c.isdigit():
            colon = data.find(b":", idx)
            if colon == -1:
                raise BencodeError("Invalid string length")
            try:
                length = int(data[idx:colon])
            except ValueError as exc:
                raise BencodeError("Invalid string length") from exc
            start = colon + 1
            end = start + length
            if end > len(data):
                raise BencodeError("String length out of range")
            return data[start:end], end
        raise BencodeError(f"Invalid token at position {idx}")
    obj, pos = _decode(0)
    if pos != len(data):
        raise BencodeError("Trailing data")
    return obj

def readTorrentPieces(fn):
    files = []
    with open(fn, 'rb') as f:
        metainfo = bdecode(f.read())
    info = metainfo[b'info']
    if b'files' in info:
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
    else: # single-file torrent
        try:
            n = info[b'name'].decode('utf-8')
        except:
            n = info[b'name'].decode('latin-1')
        files.append({'path':n, 'length':info[b'length']})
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
                print(' %d' % count, end='')
                sys.stdout.flush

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
    count = 0
    lastPerc = 0
    for d in digests:
        b = b''
        for c in d['chunks']:
            b += readBytes(torrentFiles[c['file']]['candidates'][0], c['offset'], c['length'])
        if not checkDigest(b, d['digest']):
            return False
        count += 1
        perc = int(count * 100 / len(digests))
        if perc >= lastPerc + 10:
            print(' %d%%' % perc, end='')
            sys.stdout.flush()
            lastPerc = perc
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

def getQueue(digests, torrentFiles, maxFactors):
    # the queue is an ordered list of states of digest/chunks evaluations
    # it is always ordered by len(solutions) ascending
    # chunk signifies the index of the next chunk to be evaluated
    result = []
    queue = []
    for d in digests:
        queue.append({'digest':d,'chunk':0, 'candidates':[], 'solutions':[[]], 'factors':0})
    while len(queue) > 0:
        q = queue.pop(0)
        if q['chunk'] == len(q['digest']['chunks']):
            result.append(q)
            continue
        c = q['digest']['chunks'][q['chunk']]
        if debug:
            print('          chunk %s' % c)
            print('          file %d %s' % (c['file'], torrentFiles[c['file']]))
        tf = torrentFiles[c['file']]
        q['factors'] += 1
        if maxFactors >= 0 and q['factors'] > maxFactors:
            continue
        # add all candidates to all solutions that don't contain them already
        extendedSolutions = []
        for solution in q['solutions']:
            for candidate in tf['candidates']:
                if not candidate in solution:
                    extendedSolution = copy.deepcopy(solution)
                    extendedSolution.append(candidate)
                    extendedSolutions.append(extendedSolution)
        q['solutions'] = extendedSolutions
        q['chunk'] += 1
        if len(q['solutions']) > 10000:
            print('            %d solutions, drop' % len(q['solutions']))
            continue
        q['candidates'].append(tf['candidates'])
        i = 0
        while i < len(queue) and len(queue[i]['solutions']) <= len(q['solutions']):
            i += 1
        queue.insert(i, q)
    return result

def handleComplete(t, torrentFiles, digests, outdir, files, message):
    if isComplete(torrentFiles):
        print('  %s' % message)
        if verify:
            print('    verifying complete torrent...', end='')
            sys.stdout.flush()
            if not verifyComplete(torrentFiles, digests):
                print(' failed')
                return True
            print(' successful')
        moveComplete(t, torrentFiles, outdir)
        removeComplete(torrentFiles, files)
        return True
    return False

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
        if handleComplete(t, torrentFiles, digests, outdir, files, 'complete solely based on sizes'):
            continue

        removeDuplicates(torrentFiles, 1024*1024)
        if handleComplete(t, torrentFiles, digests, outdir, files, 'complete after removing duplicates (1 MB)'):
            continue

        while True:
            print('  looking for digests with multiple candidates for only one file')
            modified = False
            queue = getQueue(digests, torrentFiles, 1)
            for q in queue:
                minDigest, minCandidates, minSolutions = q['digest'], q['candidates'], q['solutions']
                if debug:
                    print('    minimum solutions %d' % len(minSolutions))
                    print('    for digest chunks %s' % minDigest['chunks'])
                    for c in minDigest['chunks']:
                        print('      file %d %s' % (c['file'], torrentFiles[c['file']]))
                    print('    with candidates %s' % minCandidates)
                for comb in minSolutions:
                    if len(comb) > len(set(comb)):
                        print('error: non-unique comb %s' % str(comb))
                        exit(1)
                    if debug:
                        print('      trying %s' % str(comb))
                    nr = 0
                    b = b''
                    passMeansMatch = False
                    for c in minDigest['chunks']:
                        if comb[nr] in minCandidates:
                            tf = torrentFiles[c['file']]
                            if c['offset'] == 0 and c['length'] == tf['length']:
                                # entire file is completely inside the piece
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
                                    # remove all other candidates
                                    tf['candidates'] = [comb[nr]]
                                    if debug:
                                        print('          set candidate %s' % comb[nr])
                                    modified = True
                                    # only one case of multiple candidates, because getQueue(maxFactor=1)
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
                if modified or isComplete(torrentFiles):
                    break
            if isComplete(torrentFiles):
                break
            if not modified:
                if debug:
                    print('    not modified, break')
                break
        if handleComplete(t, torrentFiles, digests, outdir, files, 'complete after looking for digests with multiple candidate for only one file'):
            continue

        while True:
            print('  looking for digests with few candidates')
            modified = False
            queue = getQueue(digests, torrentFiles, -1)
            for q in queue:
                minDigest, minCandidates, minSolutions = q['digest'], q['candidates'], q['solutions']
                if debug:
                    print('    minimum solution %d' % len(minSolutions))
                    print('    for digest chunks %s' % minDigest['chunks'])
                    for c in minDigest['chunks']:
                        print('      file %d %s' % (c['file'], torrentFiles[c['file']]))
                    print('    with candidates %s' % minCandidates)
                passes = []
                failures = []
                for comb in minSolutions:
                    if len(comb) > len(set(comb)):
                        print('error: non-unique comb %s' % str(comb))
                        exit(1)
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
                        failures.append(comb)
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
                elif len(passes) > 0 and len(failures) > 0:
                    if debug:
                        print('        %d passes, %d failures' % (len(passes), len(failures)))
                        print('          passes:   %s' % passes)
                        print('          failures: %s' % failures)
                    # if there's a pass and a failure where only one file differs, the one different in the failure can be removed!
                    bad = []
                    for p in passes:
                        for f in failures:
                            countSame = 0
                            countDiff = 0
                            diff = None
                            for i in range(0, len(p)):
                                if p[i] == f[i]:
                                    countSame += 1
                                else:
                                    countDiff += 1
                                    diff = i
                            if countDiff == 1:
                                bad.append(f[diff])
                    bad = list(set(bad))
                    if len(bad) > 0:
                        if debug:
                            print('          found bad %s' % bad)
                        for c in minDigest['chunks']:
                            tf = torrentFiles[c['file']]
                            for b in bad:
                                if b in tf['candidates']:
                                    tf['candidates'].remove(b)
                                    if debug:
                                        print('          removed candidate %s' % b)
                                        print('            from tf %s' % tf)
                                    modified = True
                else:
                    if debug:
                        print('        %d passes' % len(passes))
                if isComplete(torrentFiles) or modified:
                    break
            if isComplete(torrentFiles):
                break
            if not modified:
                print('    not modified, break')
                break
        if handleComplete(t, torrentFiles, digests, outdir, files, 'complete after looking for digests with few candidates'):
            continue

        removeDuplicates(torrentFiles, 200*1024*1024)
        if handleComplete(t, torrentFiles, digests, outdir, files, 'complete after removing duplicates (200 MB)'):
            continue

        print('  incomplete')
        if debug:
            for tf in torrentFiles:
                if len(tf['candidates']) > 1:
                    print(tf['candidates'])
        remaining.append(t)

    return remaining 

def usage():
    print('usage: %s [-d] [-R] [-V] torrents-dir files-dir output-dir' % sys.argv[0])
    print('\t-d\tprint debug information (default: off)')
    print('\t-R\treally move files (default: modify nothing, dry run)')
    print('\t-V\tverify torrents completely before move (default: assume all files are present and intact)')
    exit(2)

def main():
    global debug, really, verify
    try:
        opts, args = getopt.getopt(sys.argv[1:], 'dRV')
    except getopt.GetoptError as err:
        print(err)
        usage()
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

    print('searching %s for files...' % filesDir, end='')
    files = {}
    findFiles(filesDir, files)
    print('\nfound %d files' % len(files))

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
