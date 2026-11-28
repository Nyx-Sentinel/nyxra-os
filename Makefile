MKOSI ?= mkosi
KEYS  ?= keys

.PHONY: keys build build-test test check clean

keys:
	mkdir -p $(KEYS) && chmod 700 $(KEYS)
	[ -s $(KEYS)/db.key ] || openssl req -new -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=Nyxra OS Secure Boot (dev)" -keyout $(KEYS)/db.key -out $(KEYS)/db.crt
	[ -s $(KEYS)/verity.key ] || openssl req -new -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=Nyxra OS verity (dev)" -keyout $(KEYS)/verity.key -out $(KEYS)/verity.crt
	[ -s $(KEYS)/pcr.key ] || openssl req -new -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=Nyxra OS PCR policy (dev)" -keyout $(KEYS)/pcr.key -out $(KEYS)/pcr.crt
	chmod 600 $(KEYS)/*.key

build:
	tools/check-keys.sh $(KEYS)
	$(MKOSI) -f build

build-test:
	tools/check-keys.sh $(KEYS)
	$(MKOSI) --profile test -f build

test:
	python3 -m pytest tests/ -v

check:
	python3 -m pytest tests/ -v -m "not vm"

clean:
	$(MKOSI) clean
