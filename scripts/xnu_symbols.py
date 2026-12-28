"""Symbol names of the XNU kernel of a build tree, for the archives that must not collide with it."""
import shutil
import subprocess
from pathlib import Path

OBJ = 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837'


def defined_names(paths, global_only):
    """Defined symbol names of Mach-O files, archives, or LLVM bitcode objects."""
    # With XNU_BUILD_LTO=1 the objects may include LLVM bitcode: cctools' nm cannot read
    # those, llvm-nm reads both. kernel_names() prefers the linked checkpoint kernel, so this only
    # matters when that checkpoint is absent.
    llvm_nm = shutil.which('llvm-nm')
    tool = [llvm_nm] if llvm_nm else ['xcrun', 'nm']
    names = set()
    paths = [str(path) for path in paths]
    for start in range(0, len(paths), 200):
        command = [*tool, *(['-g'] if global_only else []), '-U', '-j', *paths[start:start + 200]]
        names |= {line.strip() for line in subprocess.check_output(command, text=True).splitlines() if line.startswith('_')}
    return names


def kernel_names(root, global_only=True):
    """Names of the XNU kernel alone: the recorded checkpoint kernel if present, else the objects of this tree's XNU link
    (link.filelist in non-LTO builds, or nonltolink.filelist + justlto.o when CONFIG_XNU_BUILD_LTO=y).
    A kernel linked with the archives of this tree would contain their own names, so it is not used."""
    root = Path(root)
    checkpoint = root / 'build/xnu/checkpoints/native-4k-user-abi/kernel.macho'
    if checkpoint.is_file():
        return defined_names([checkpoint], global_only)
    obj_dir = root / OBJ
    filelist = obj_dir / 'link.filelist'
    nonlto = obj_dir / 'nonltolink.filelist'
    justlto = obj_dir / 'justlto.o'
    raw_objects = []
    if filelist.is_file():
        raw_objects = [line.strip() for line in filelist.read_text().splitlines() if line.strip()]
    elif justlto.exists() or nonlto.is_file():
        if nonlto.is_file():
            raw_objects.extend(line.strip() for line in nonlto.read_text().splitlines() if line.strip())
        if justlto.is_dir():
            raw_objects.extend(str(p) for p in sorted(justlto.glob('*.o')))
        elif justlto.is_file():
            raw_objects.append(str(justlto))
    else:
        raise SystemExit('No XNU symbol names: run a kernel pass first (it writes link.filelist or justlto.o)')
    resolved = [Path(name) if Path(name).is_absolute() else obj_dir / name for name in raw_objects]
    # A pass whose compile failed leaves its filelist naming objects it did not produce; the next pass rebuilds them and its
    # link sees them, so only the objects that exist are read here.
    names = defined_names([path for path in resolved if path.is_file()], global_only)
    # The link also exports aliases (all-alias.exp: "_real _alias") that no object defines under that name.
    aliases = obj_dir / 'all-alias.exp'
    if aliases.is_file():
        names |= {word for line in aliases.read_text().splitlines() for word in line.split() if word.startswith('_')}
    return names
