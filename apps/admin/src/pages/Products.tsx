import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';

import { useCtx } from '@/components/Layout';
import { Button, Empty, ErrorText, Input, Loaded, Panel, Textarea, Title } from '@/components/ui';
import { api, API_URL, fileForm } from '@/lib/api';
import { lines, problem, productForm } from '@/lib/forms';
import { isManager, type Product } from '@/lib/types';

function Editor({ product, onDone }: { product: Product | null; onDone: () => void }) {
  const [name, setName] = useState(product?.name ?? '');
  const [slug, setSlug] = useState(product?.slug ?? '');
  const [domains, setDomains] = useState(product?.domains.join('\n') ?? '');
  const [logo, setLogo] = useState<File | null>(null);
  const [invalid, setInvalid] = useState<string | null>(null);
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: async (body: unknown) => {
      const saved = product
        ? await api<Product>(`/products/${product.id}`, 'PUT', body)
        : await api<Product>('/products', 'POST', body);
      if (logo) await api(`/products/${saved.id}/logo`, 'PUT', fileForm(logo));
    },
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ['products'] });
      onDone();
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const body = { name, slug, domains: lines(domains) };
    const bad = problem(productForm, body);
    setInvalid(bad);
    if (!bad) save.mutate(body);
  };
  return (
    <Panel>
      <form onSubmit={submit} noValidate className="flex flex-col gap-3">
        <Input label="Name" value={name} onChange={(e) => setName(e.target.value)} />
        <Input
          label="Slug"
          hint="Short id, for example orvynpms"
          value={slug}
          onChange={(e) => setSlug(e.target.value)}
        />
        <Textarea
          label="Website domains"
          hint="One per line, for example app.example.com"
          value={domains}
          onChange={(e) => setDomains(e.target.value)}
        />
        <Input
          label="Logo"
          type="file"
          accept="image/png,image/jpeg"
          onChange={(e) => setLogo(e.target.files?.[0] ?? null)}
        />
        <ErrorText error={invalid ?? save.error} />
        <div className="flex gap-2">
          <Button type="submit" disabled={save.isPending}>
            Save product
          </Button>
          <Button variant="plain" onClick={onDone}>
            Cancel
          </Button>
        </div>
      </form>
    </Panel>
  );
}

export function Products() {
  const { me } = useCtx();
  const query = useQuery({ queryKey: ['products'], queryFn: () => api<Product[]>('/products') });
  const [editing, setEditing] = useState<Product | 'new' | null>(null);
  const manage = isManager(me.role);
  return (
    <>
      <Title
        text="Products"
        description="Each app Maya teaches. Pick one in the menu to set it up."
      >
        {manage && <Button onClick={() => setEditing('new')}>New product</Button>}
      </Title>
      {editing && (
        <Editor
          key={editing === 'new' ? 'new' : editing.id}
          product={editing === 'new' ? null : editing}
          onDone={() => setEditing(null)}
        />
      )}
      <Loaded query={query}>
        {(products) =>
          products.length === 0 ? (
            <Empty
              title="No products yet"
              hint="Create your first product to teach the AI about it."
            />
          ) : (
            products.map((p) => (
              <Panel key={p.id}>
                <div className="flex flex-wrap items-center gap-3">
                  {p.has_logo && (
                    <img
                      src={`${API_URL}/products/${p.id}/logo`}
                      alt=""
                      className="size-10 rounded object-contain"
                    />
                  )}
                  <div className="mr-auto">
                    <p className="font-semibold">{p.name}</p>
                    <p className="text-sm text-ink/70">
                      {p.slug} · {p.domains.join(', ') || 'no domains'}
                    </p>
                  </div>
                  <Link
                    className="text-sm font-medium text-primary underline"
                    to={`/p/${p.id}/documents`}
                  >
                    Open
                  </Link>
                  {manage && (
                    <Button variant="plain" onClick={() => setEditing(p)}>
                      Edit
                    </Button>
                  )}
                </div>
              </Panel>
            ))
          )
        }
      </Loaded>
    </>
  );
}
