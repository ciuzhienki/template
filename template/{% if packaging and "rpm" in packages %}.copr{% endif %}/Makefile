# TEMPLATE MANAGED
# The source RPM for Copr, whose "make srpm" method runs this as root, with network, in a Fedora chroot: make -f .copr/Makefile srpm outdir=<dir> spec=<spec>. The package in Copr leaves its Subdirectory empty and sets its Spec File to the spec in packaging/rpm/.
srpm:
	dnf -y install cargo git-core jq rpm-build tar xz
	scripts/package/srpm -o "$(outdir)"
