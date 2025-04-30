import React from 'react';
import { Layout } from './components/Layout';
import { AppProvider } from './context/AppContext';
import { QueryInterface } from './components/QueryInterface';

function App() {
  return (
    <AppProvider>
      <Layout>
        <QueryInterface />
      </Layout>
    </AppProvider>
  );
}

export default App;