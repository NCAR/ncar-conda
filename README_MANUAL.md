# Maintaining NPL environments by hand

[README.md](README.md) describes the normal route, `util/npl-env`. This file has the commands it runs,
for when you want to skip the wrapper, do something it doesn't cover, or see how the pieces fit.
Run everything from the repo root, after the Setup steps in README.md.

`util/npl-env` doesn't yet cover one release-only step, the Jupyter kernel for a new release. That's only here.

## 1. Write the spec

Copy the newest spec dir of the same kind and edit it (`util/npl-env new` does this):
```bash
mkdir envs/npl/npl-2027a
cp envs/npl/npl-2026b/{environment.yml,env_vars} envs/npl/npl-2027a/
# edit name:, python=, and packages in environment.yml; review env_vars
```
Don't copy `versions.yml`: the build writes the new one.

## 2. Build it

```bash
mkdir -p /glade/derecho/scratch/$USER/npl-scratch/builds     # PBS fails the job if the -o dir is missing
qsub -A <project> -v SPEC=envs/npl/npl-2027a \
     -o /glade/derecho/scratch/$USER/npl-scratch/builds/ util/build_env.pbs
```
The job creates `/glade/work/$USER/conda-envs/npl-2027a` and writes `versions.yml` into the spec dir (only if
the spec dir has none yet; otherwise the new lock stays in `.../npl-scratch/builds/npl-2027a/`).
It runs on Casper (`casper@casper-pbs`), submitted from a Casper or Derecho login node. The job header
lists every option. Useful ones:
- `FROM=lock`: by default the build solves `environment.yml`, so it gets the newest conda-forge
  packages that fit. `FROM=lock` skips the solve and installs exactly the packages and builds listed in
  a lock file (`versions.yml`), so the result is identical to the env that lock came from. Use it to
  rebuild an old env, or to stage a release as a copy of a tested develop month:
  `-v SPEC=envs/npl/npl-2027a,FROM=lock,LOCK=envs/npl-dev/npl-dev-2026.12/versions.yml`.
- `PREFIX=<path>`: build somewhere else (the job stops if the prefix already exists).
- `OUTROOT=<dir>`: put the build dir and lock copy there instead of `.../npl-scratch`.
- `REPORT=1`: also save the results as `.../npl-scratch/builds/npl-2027a/REPORT.md`.

The "=== Results" section at the end of the PBS log must say MPI builds `ok` and tests `ok`.
Look through the package changes for major-version jumps.

## 3. Test it

```bash
# prints the plan; add --submit to submit the jobs (and --show-qsub to print the qsub commands)
tests/jobs/submit_node_tests.sh -A <project> <control prefix> <candidate prefix>
```
`<control prefix>` is the current env used as the baseline (e.g. `/glade/u/apps/opt/conda/envs/npl-2025b`);
`<candidate prefix>` is the new env. For an env built from a lock, add `--candidate-spec <its environment.yml>`
(and `--control-spec` for the control). README.md "Testing" explains the options and the reports.

## 4. Release notes

```bash
python3 util/diff_versions.py envs/npl/npl-2026b/versions.yml envs/npl/npl-2027a/versions.yml \
    --spec-old envs/npl/npl-2026b/environment.yml --spec-new envs/npl/npl-2027a/environment.yml
```
Without `--spec-old/--spec-new` it diffs every package in the two locks instead of only the requested ones.

## 5. Commit

Commit `environment.yml`, `env_vars` and `versions.yml` on a branch named after the env, off `main`, and open a
pull request with the release notes as its description. Generated reports stay in scratch.
After a **release** PR merges, tag it: `git tag -a npl-2027a -m npl-2027a && git push origin npl-2027a`.
Develop months aren't tagged; their spec dirs in `main` are the record.

## 6. System install (csgteam)

### Make it available as a system conda env

This lets users activate the env by name, by creating it under `/glade/u/apps/opt/miniforge/envs`.
Install from the committed `versions.yml` to reproduce exactly what was tested:
```bash
conda env create -p /glade/u/apps/opt/miniforge/envs/npl-2027a -f envs/npl/npl-2027a/versions.yml
util/install_env_vars /glade/u/apps/opt/miniforge/envs/npl-2027a envs/npl/npl-2027a/env_vars
```
Do this in a batch job, or as `build_env.pbs` with `-v SPEC=envs/npl/npl-2027a,FROM=lock,PREFIX=/glade/u/apps/opt/miniforge/envs/npl-2027a`
(what `util/npl-env build --target prod` submits).

### Make it available in Jupyter as a kernel

Add the JupyterHub kernel by copying the previous release's kernel (as csgteam).
`bin/create_conda_kernel` is not used for this: it writes to the personal kernel directory of whoever runs it,
so only that user sees the kernel.

Use the previous release as a template and change the launcher and name. This example goes from npl-2026b
to npl-2027a (the same works for a new develop-style kernel, e.g. one following another link):
```bash
old=/glade/u/apps/opt/jhub-kernels/npl/npl-2026b      # previous release
new=/glade/u/apps/opt/jhub-kernels/npl/npl-2027a

# use old env as the template
cp -rp "$old" "$new"

# update the launcher
sed -i 's/^npl_version=2026b$/npl_version=2027a/' "$new/launcher"

# update the kernel name
sed -i 's|npl-2026b/launcher|npl-2027a/launcher|; s|"NPL 2026b"|"NPL 2027a"|' "$new/kernel.json"

# symlink to make kernel available in list for Jupyter
ln -s "$new" /glade/u/apps/jupyterhub/csg-managed/prod/kernels/npl-2027a
```
The launcher activates `/glade/u/apps/opt/miniforge/envs/npl-$npl_version` and logs each kernel start to
`/glade/derecho/scratch/csgteam/logs/jhkernels/`. JupyterHub lists every link in `prod/kernels/`, so older
releases stay available unless you remove them manually. The kernel appears in a newly started JupyterHub server.

Move the `npl` symlink when the release becomes the default (`util/npl-env promote` does this). It is in the legacy root (CSG's call):
```bash
cd /glade/u/apps/opt/conda/envs          # npl -> npl-2025b today
ln -sfn /glade/u/apps/opt/miniforge/envs/npl-2027a npl.new && mv -T npl.new npl
ls -l npl
```

### The npl-dev link and kernel

The "NPL Dev" kernel activates the `npl-dev` link, so a new month needs no kernel change, only the link
(`util/npl-env promote` does this). Replace the link in one step, so it never points nowhere:
```bash
cd /glade/u/apps/opt/miniforge/envs
ln -sfn npl-dev-2027.01 npl-dev.new && mv -T npl-dev.new npl-dev
ls -l npl-dev
```

## 7. Add packages to an existing NPL (csgteam)

`util/npl-env add npl-2026b <pkg> [<pkg>...] --target prod --yes` does this. By hand, in a batch job:
```bash
p=/glade/u/apps/opt/miniforge/envs/npl-2026b
conda install -p $p --override-channels -c conda-forge --dry-run <pkg>    # check nothing installed changes
conda install -p $p --override-channels -c conda-forge -y <pkg>
conda env export -p $p | sed 's/^name: .*/name: npl-2026b/' > envs/npl/npl-2026b/versions.yml
```
Then add the package to `envs/npl/npl-2026b/environment.yml` by hand, review `git diff`, and commit both files.

Don't use `util/refresh_yaml` for this on an env that was installed from its lock, which is every env since
npl-2026b. It writes `environment.yml` from conda's history, and a lock install records all ~780 packages as
requested, so the ~100-line spec would become ~780 exact pins. It's still fine for `versions.yml`.

## 8. Remove old develop envs

Keep the 3 newest develop envs. Older ones can be rebuilt from their month's lock (`FROM=lock`). Check the
`npl-dev` link doesn't point at the one you remove, then `rm -rf` it (`util/npl-env prune` prints the list).
