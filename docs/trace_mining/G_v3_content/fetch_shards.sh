#!/bin/bash
# Download v3 formal shard archives from Git LFS at a pinned commit, verify sha256, extract under $R.
set -u
REPO=/data/user_data/demiw/multiagent-communication-plans-backup
R=/data/user_data/demiw/capstone_md/nb32_v3
C=$(cat $R/SOURCE_COMMIT)
cd $REPO
while read -r f; do
  n=$(basename "$f" .tar.zst)
  [ -f "$R/_tar/$n.DONE" ] && continue
  oid=$(git show $C:"$f" | awk '/^oid sha256:/{sub("sha256:","",$2);print $2}')
  git lfs fetch origin $C --include="$f" >/dev/null 2>&1
  git show $C:"$f" | git lfs smudge > "$R/_tar/$n.tar.zst" 2>/dev/null
  got=$(sha256sum "$R/_tar/$n.tar.zst" | cut -d' ' -f1)
  if [ "$got" != "$oid" ]; then echo "$(date -u +%FT%TZ) FAIL sha $n" >> $R/fetch.log; continue; fi
  if zstd -dc "$R/_tar/$n.tar.zst" | tar -x -C "$R" --exclude='*/source/*'; then
    echo "$oid" > "$R/_tar/$n.DONE"; rm -f "$R/_tar/$n.tar.zst"; echo "$(date -u +%FT%TZ) OK $n" >> $R/fetch.log
  else echo "$(date -u +%FT%TZ) FAIL extract $n" >> $R/fetch.log; fi
done < $R/shard_list.txt
echo "$(date -u +%FT%TZ) ALL_PASSES_DONE" >> $R/fetch.log
